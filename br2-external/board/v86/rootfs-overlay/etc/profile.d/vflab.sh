# Learner shell on ttyS0: an Ubuntu-like prompt (user@host:dir$) and home.
export HOME="${HOME:-/root}"
PS1='\u@\h:\w\$ '
cd "$HOME" 2>/dev/null || true
