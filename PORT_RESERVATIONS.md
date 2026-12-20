# Local Port Reservations

The following local ports are reserved for these projects:

| Project | Frontend | API / backend | Shared service |
|---|---:|---:|---:|
| Pulse Desk | 5173 | 8000 | none |
| Helo App | 3000 | project-specific | none |
| ArthaLens | 5174 | 8014 | Ollama 11434 |

ArthaLens must not use 3000, 5173, or 8000. Ollama remains on its standard local
port 11434. Helo is reserved first after Pulse Desk, then ArthaLens uses the next
non-conflicting dedicated slots.
