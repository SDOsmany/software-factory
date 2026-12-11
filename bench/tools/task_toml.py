"""Write a task.toml. Usage: task_toml.py NAME SIZE CATEGORY AGENT_TIMEOUT_SEC"""
import sys
from pathlib import Path

name, size, category, timeout = sys.argv[1:5]
(Path(__file__).resolve().parents[1] / "tasks" / name / "task.toml").write_text(f'''schema_version = "1.4"

[task]
name = "software-factory/{name}"
version = "1.0.0"
authors = []
keywords = ["greenfield", "{size}"]

[metadata]
author_name = "software-factory"
difficulty = "{ {'small': 'easy', 'medium': 'medium', 'large': 'hard'}[size] }"
category = "{category}"
tags = ["greenfield", "size-{size}"]

[verifier]
timeout_sec = 900.0

[agent]
# Same limit for every arm. Larger products get more time.
timeout_sec = {float(timeout)}

[environment]
build_timeout_sec = 900.0
cpus = 2
memory_mb = 4096
storage_mb = 10240
gpus = 0
mcp_servers = []

[verifier.env]

[solution.env]
''')
