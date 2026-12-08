# Security Policy

- `storyboard-mcp` invokes `ffmpeg` and `ffprobe` exclusively via argument arrays (`subprocess.run([...])` without `shell=True`) to prevent command injection.
- When running `storyboard-mcp serve-mcp` in untrusted environments, restrict filesystem access to dedicated workspace directories.
- Report vulnerabilities privately via GitHub Security Advisories.
