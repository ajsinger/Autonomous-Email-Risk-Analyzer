# app_agent/launch_agents.py
import multiprocessing
import os
import sys

def run_agent(agent_name: str):
    here = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.join(here, "..")  # Go up one level from app_agent/
    
    # Add the project root to the Python path for the new process
    os.environ['PYTHONPATH'] = project_root + os.pathsep + os.environ.get('PYTHONPATH', '')
    
    cmd = f'{sys.executable} -m app_agent.loop --agent_name {agent_name}'
    print(f"[launcher] starting {agent_name}: {cmd}")
    os.system(cmd)

if __name__ == "__main__":
    agent_names = ["Agent_Alpha", "Agent_Beta"]
    procs = []
    
    print("[launcher] Starting agent processes...")
    for name in agent_names:
        p = multiprocessing.Process(target=run_agent, args=(name,), daemon=False)
        p.start()
        procs.append(p)
    
    print("[launcher] All agents started")
    for p in procs:
        p.join()