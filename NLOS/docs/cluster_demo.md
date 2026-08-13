# Cluster Demo - Distributed NLOS + Gedanken-IPC

## Setup (two terminals / processes)

**Terminal 1 (node1, port 8001):**
```powershell
cd D:\NaturalLanguageOS
.\.venv\Scripts\python.exe -c "
from layers.runtime.session_runtime import NLOSSession
from pathlib import Path
import sys
sys.path.insert(0, '.')
sess = NLOSSession(Path('.'), kernel_model=None)
sess.distributed_node = None  # will be created on connect
sess.run_interactive()
"
```

In the REPL:
```
/cluster connect 127.0.0.1:8002
/thought send node2:1 "repair memory pressure from node1"
/cluster delegate "find and fix alpha threshold anomalies"
```

**Terminal 2 (node2, port 8002):**
Same as above but the session will listen on 8002.

## Expected

- Nodes connect
- Thought sent over network and received (logged on receiver)
- Task delegated, kernel on remote node processes it, result returned (or timeout in pure sim if no full result push)

See qemu_cluster_test.log for a recorded run.

## Test
```powershell
python tests\cluster_ipc_test.py
```
Should show connection, thought send, and "TEST PASSED".
