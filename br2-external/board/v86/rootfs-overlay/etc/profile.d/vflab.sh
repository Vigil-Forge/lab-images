# Learner shell on ttyS0: an Ubuntu-like prompt (user@host:dir$) and home.
export HOME="${HOME:-/root}"
PS1='\u@\h:\w\$ '
cd "$HOME" 2>/dev/null || true
# Lab tools live in /usr/local/bin (vf-net, vf-enter in the network guest).
# Login shells get it here; the check agent and the shells it starts get it
# from vf-check-agent.
case ":$PATH:" in *:/usr/local/bin:*) ;; *) PATH="/usr/local/bin:$PATH"; export PATH ;; esac
