# Memory

Session state lives in `data/sessions/{session_id}.json`.

The stored memory contains:

- recent user and assistant messages
- persistent todo tasks
- `last_active_task_id`

At the start of each turn, the runtime reads this file and injects a concise memory summary after the system prompt. Tool calls can update the in-memory session immediately. At the end of the turn, the final user and assistant messages are saved back to disk.

