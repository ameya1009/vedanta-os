# Security Policy
- Report vulnerabilities privately to `ameyakshirsagar02@gmail.com`.
- Restricts ingestion to `.md` / `.txt` files within the resolved root directory (path-traversal guard) with a 1 MB per-file cap.
- Zero hardcoded API keys; offline extractive fallback avoids accidental data exfiltration.
- Runs as non-root `appuser` in Docker.
