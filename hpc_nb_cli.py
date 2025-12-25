#!/usr/bin/env python3

import subprocess
import re
import time
import os
import tomllib
from pathlib import Path
import signal
import psutil  # 需要 pip install psutil


SCP_PATH = r"C:\Windows\System32\OpenSSH\scp.exe"
SSH_PATH = r"C:\Windows\System32\OpenSSH\ssh.exe"

logger = print  # 默认打印到控制台

def set_logger(func):
    global logger
    logger = func
    
# -------------------------
# 生成 Slurm 脚本
# -------------------------
def generate_slurm_script(args):
    script = f"""#!/bin/bash
#SBATCH --job-name=jupyter
#SBATCH --time={args.time}
#SBATCH --partition={args.partition}
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --mem={args.mem}
#SBATCH --cpus-per-task={args.cpus}
#SBATCH --output=jupyter-%j.log

module load Anaconda3/2024.06
source activate {args.conda}

jupyter lab --no-browser --port={args.port} --ip=0.0.0.0
"""
    script_path = "jupyter_job.sh"
    with open(script_path, "w", newline="\n") as f:
        f.write(script)
    abs_path = os.path.abspath(script_path)
    return abs_path


# -------------------------
# SCP 脚本到 HPC
# -------------------------
def scp_to_hpc(script_path, args):
    scp_cmd = [
        SCP_PATH,
        "-i",
        args.key,
        script_path,
        f"{args.user}@{args.host}:~/",
    ]
    subprocess.run(scp_cmd, check=True)


# -------------------------
# 提交 Slurm job
# -------------------------
def submit_slurm_job(args, script_path):
    ssh_cmd = [
        SSH_PATH,
        "-i",
        os.path.abspath(args.key),
        f"{args.user}@{args.host}",
        f"sbatch jupyter_job.sh",
    ]
    result = subprocess.run(ssh_cmd, capture_output=True, text=True)
    stdout = result.stdout.strip()
    m = re.search(r"Submitted batch job (\d+)", stdout)
    if not m:
        raise RuntimeError("Failed to get job ID")
    job_id = m.group(1)
    return job_id


# -------------------------
# 轮询日志获取 Jupyter URL
# -------------------------
def poll_job_log(args, job_id):
    log_path = f"jupyter-{job_id}.log"
    url = None
    while True:
        ssh_cmd = [
            SSH_PATH,
            "-i",
            os.path.abspath(args.key),
            f"{args.user}@{args.host}",
            f"tail -n 20 {log_path}",
        ]
        proc = subprocess.run(ssh_cmd, capture_output=True, text=True)
        log_text = proc.stdout
        logger(log_text)
        if "To access the server" in log_text:
            pattern = r"https?://([a-zA-Z0-9.-]+):\d+"
            matches = re.findall(pattern, log_text)
            remote_hosts = [h for h in matches if not h.startswith("127.")]
            logger(remote_hosts)
            url = remote_hosts[0]
            break
        time.sleep(5)
    return url


# -------------------------
# 启动 SSH 隧道
# -------------------------
def start_ssh_tunnel(args, compute_node_addr):
    ssh_cmd = [
        SSH_PATH,
        "-N",
        "-L",
        f"{args.port}:{compute_node_addr}:{args.port}",
        f"{args.user}@{args.host}",
        "-i",
        args.key,
    ]
    logger(ssh_cmd)

    if os.name == "nt":
        DETACHED = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        p = subprocess.Popen(ssh_cmd, creationflags=DETACHED)
    else:
        # Linux/macOS
        p = subprocess.Popen(ssh_cmd, preexec_fn=os.setpgrp)

    return p.pid


# -------------------------
# 检查状态
# -------------------------
def get_status_dict(args):
    result_dict = {
        "tunnel_pid_list": [],
        "hpc_job_id_list": []
    }
    # 检查本地 SSH tunnel
    cmd = f'netstat -ano | findstr {args.port}'
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    output = result.stdout.strip()
    pids = []
    for line in output.splitlines():
        # netstat 输出最后一列是 PID
        parts = line.split()
        if parts:
            pid = parts[-1]
            pids.append(pid)
    result_dict["tunnel_pid_list"] = pids
    
    # 检查 Slurm job
    ssh_cmd = [
        SSH_PATH,
        "-i",
        args.key,
        f"{args.user}@{args.host}",
        "squeue -u $USER -o '%i %j %T'",  # 这里的命令在远程执行
    ]
    
    result = subprocess.run(ssh_cmd, capture_output=True, text=True)
    jobs = result.stdout.strip().splitlines()[1:]
    jupyter_jobs = [line for line in jobs if "jupyter" in line]
    result_dict["hpc_job_id_list"] = [job.split()[0] for job in jupyter_jobs]
    return result_dict

    
    

    
def connect(args):
    script_path = generate_slurm_script(args)
    scp_to_hpc(script_path, args)
    job_id = submit_slurm_job(args, script_path)
    logger(f"[*] Job submitted, ID: {job_id}")
    jupyter_url = poll_job_log(args, job_id)
    logger(f"[*] Jupyter URL found: {jupyter_url}")
    pid = start_ssh_tunnel(args, jupyter_url)
    logger(f"[*] Local SSH tunnel started, PID {pid}")
    logger(f"[*] You can access Jupyter at: http://127.0.0.1:{args.port}")

def get_status(args):
    logger(get_status_dict(args))


def disconnect(args):
    result_dict = get_status_dict(args)
    # 关闭本地 SSH tunnel
    for pid in result_dict["tunnel_pid_list"]:
        cmd = ["taskkill", "/F", "/PID", str(pid)]
        subprocess.run(cmd, capture_output=True, text=True)

    # 取消 Slurm job
    for job_id in result_dict["hpc_job_id_list"]:
        logger(f"[*] Cancelling Slurm job {job_id}")
        ssh_cancel_cmd = [
            SSH_PATH,
            "-i",
            args.key,
            f"{args.user}@{args.host}",
            f"scancel {job_id}",  # 这里的命令在远程执行
        ]
        subprocess.run(ssh_cancel_cmd)
    logger("All processes and jobs have been stopped.")
    logger(get_status_dict(args))