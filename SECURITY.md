# Security Policy

## Local-First Execution Model

TeXPad Studio binds to `127.0.0.1` (`http://127.0.0.1:8765`) by default and avoids outbound telemetry. Optional Ollama calls go strictly to the configured local endpoint (`http://127.0.0.1:11434`).

## Reporting Vulnerabilities

If you find a path-traversal issue, command-injection vector in TeX/MCP wrappers, or unsafe file handling, please report it privately to `n.arpan@iitg.ac.in` rather than posting a public issue with exploit details.
