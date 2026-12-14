# Lab tools live in /usr/local/bin (vf-net, vf-enter).
case ":$PATH:" in *:/usr/local/bin:*) ;; *) PATH="/usr/local/bin:$PATH"; export PATH ;; esac
