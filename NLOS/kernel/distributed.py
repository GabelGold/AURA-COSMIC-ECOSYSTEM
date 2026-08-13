"""
H10: Distributed NLOS (simple P2P task distribution).

Two instances can send tasks to each other over sockets.
"""

import socket
import threading
import json
import time
from typing import Dict, Any, Callable, Optional

class DistributedNode:
    def __init__(self, host: str = "0.0.0.0", port: int = 9000, kernel: Any = None):
        self.host = host
        self.port = port
        self.kernel = kernel
        self.peers: Dict[str, tuple] = {}  # peer_id -> (host, port)
        self.running = False
        self.server_thread = None
        self.tasks: Dict[str, Dict[str, Any]] = {}

    def start_server(self):
        self.running = True
        def server():
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((self.host, self.port))
            s.listen(5)
            print(f"[CLUSTER] Listening on {self.host}:{self.port}")
            while self.running:
                try:
                    conn, addr = s.accept()
                    data = conn.recv(4096)
                    if data:
                        msg = json.loads(data.decode())
                        self._handle_message(msg, conn, addr)
                    conn.close()
                except Exception:
                    pass
        self.server_thread = threading.Thread(target=server, daemon=True)
        self.server_thread.start()

    def _handle_message(self, msg: Dict, conn, addr):
        mtype = msg.get("type")
        if mtype == "task":
            task_id = msg["task_id"]
            self.tasks[task_id] = msg
            # Let main kernel solve the subtask
            if self.kernel:
                result = self.kernel.deliberate(
                    working_context=[{"role": "system", "content": f"Distributed task: {msg['payload']}"}],
                    current_mode="interactive",
                    identity_summary="You are part of a distributed NLOS cluster.",
                    available_primitives=["respond"],
                    user_input=msg.get("payload")
                )
                self.send_result(msg["from"], task_id, result)
        elif mtype == "result":
            self.tasks[msg["task_id"]]["result"] = msg["result"]

    def connect_peer(self, peer_host: str, peer_port: int):
        peer_id = f"{peer_host}:{peer_port}"
        self.peers[peer_id] = (peer_host, peer_port)
        print(f"[CLUSTER] Connected to peer {peer_id}")

    def send_task(self, peer_id: str, payload: str) -> str:
        if peer_id not in self.peers:
            return "unknown peer"
        host, port = self.peers[peer_id]
        task_id = f"task-{int(time.time()*1000)}"
        msg = {
            "type": "task",
            "task_id": task_id,
            "from": f"{self.host}:{self.port}",
            "payload": payload
        }
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.connect((host, port))
            s.send(json.dumps(msg).encode())
            s.close()
            self.tasks[task_id] = {"sent_to": peer_id, "payload": payload}
            return task_id
        except Exception as e:
            return f"send failed: {e}"

    def send_result(self, to: str, task_id: str, result: Any):
        try:
            host, port = to.split(":")
            msg = {"type": "result", "task_id": task_id, "result": str(result)[:500]}
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.connect((host, int(port)))
            s.send(json.dumps(msg).encode())
            s.close()
        except:
            pass

    def list_tasks(self) -> Dict[str, Any]:
        return self.tasks

    def stop(self):
        self.running = False

# Global
distributed_node = None
