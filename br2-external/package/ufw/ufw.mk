################################################################################
#
# ufw
#
################################################################################

UFW_VERSION = 0.36.2
UFW_SITE = https://launchpad.net/ufw/0.36/$(UFW_VERSION)/+download
UFW_LICENSE = GPL-3.0
UFW_LICENSE_FILES = COPYING
UFW_DEPENDENCIES = python3 iptables

UFW_PYDIR = $(TARGET_DIR)/usr/lib/python$(PYTHON3_VERSION_MAJOR)/site-packages/ufw

# Same substitutions setup.py makes in common.py.
define UFW_BUILD_CMDS
	sed -i \
		-e 's%#CONFIG_PREFIX#%/etc%g' \
		-e 's%#STATE_PREFIX#%/lib/ufw%g' \
		-e 's%#PREFIX#%/usr%g' \
		-e 's%#IPTABLES_DIR#%/usr/sbin%g' \
		-e 's%#SHARE_DIR#%/usr/share/ufw%g' \
		$(@D)/src/common.py
	sed -i '1s%^#.*python.*%#!/usr/bin/env python3%' $(@D)/src/ufw
endef

define UFW_INSTALL_TARGET_CMDS
	mkdir -p $(UFW_PYDIR) $(TARGET_DIR)/lib/ufw $(TARGET_DIR)/etc/ufw/applications.d \
		$(TARGET_DIR)/etc/default $(TARGET_DIR)/usr/share/ufw/messages
	for f in __init__ applications backend backend_iptables common frontend parser util; do \
		$(INSTALL) -m 0644 $(@D)/src/$$f.py $(UFW_PYDIR)/$$f.py || exit 1; \
	done
	$(INSTALL) -D -m 0755 $(@D)/src/ufw $(TARGET_DIR)/usr/sbin/ufw
	$(INSTALL) -m 0755 $(@D)/src/ufw-init $(TARGET_DIR)/lib/ufw/ufw-init
	$(INSTALL) -m 0644 $(@D)/src/ufw-init-functions $(TARGET_DIR)/lib/ufw/ufw-init-functions
	$(INSTALL) -m 0644 $(@D)/profiles/* $(TARGET_DIR)/etc/ufw/applications.d/
	$(INSTALL) -m 0644 $(@D)/conf/ufw.defaults $(TARGET_DIR)/etc/default/ufw
	$(INSTALL) -m 0644 $(@D)/conf/ufw.conf $(@D)/conf/sysctl.conf $(TARGET_DIR)/etc/ufw/
	$(INSTALL) -m 0640 $(@D)/conf/before.rules $(@D)/conf/after.rules \
		$(@D)/conf/before6.rules $(@D)/conf/after6.rules \
		$(@D)/conf/user.rules $(@D)/conf/user6.rules $(TARGET_DIR)/etc/ufw/
	$(INSTALL) -m 0640 $(@D)/src/before.init $(@D)/src/after.init $(TARGET_DIR)/etc/ufw/
	# setup.py's second pass: fill the placeholders in every installed
	# file (script, init helpers, rules, defaults, hooks).
	sed -i \
		-e 's%#CONFIG_PREFIX#%/etc%g' \
		-e 's%#PREFIX#%/usr%g' \
		-e 's%#STATE_PREFIX#%/lib/ufw%g' \
		-e 's%#VERSION#%$(UFW_VERSION)%g' \
		$(TARGET_DIR)/usr/sbin/ufw \
		$(TARGET_DIR)/lib/ufw/ufw-init $(TARGET_DIR)/lib/ufw/ufw-init-functions \
		$(TARGET_DIR)/etc/default/ufw $(TARGET_DIR)/etc/ufw/ufw.conf \
		$(TARGET_DIR)/etc/ufw/sysctl.conf \
		$(TARGET_DIR)/etc/ufw/before.rules $(TARGET_DIR)/etc/ufw/after.rules \
		$(TARGET_DIR)/etc/ufw/before6.rules $(TARGET_DIR)/etc/ufw/after6.rules \
		$(TARGET_DIR)/etc/ufw/before.init $(TARGET_DIR)/etc/ufw/after.init
	# ... and its pristine copies of the rules files.
	mkdir -p $(TARGET_DIR)/usr/share/ufw/iptables
	cp $(TARGET_DIR)/etc/ufw/before.rules $(TARGET_DIR)/etc/ufw/after.rules \
		$(TARGET_DIR)/etc/ufw/before6.rules $(TARGET_DIR)/etc/ufw/after6.rules \
		$(TARGET_DIR)/etc/ufw/user.rules $(TARGET_DIR)/etc/ufw/user6.rules \
		$(TARGET_DIR)/usr/share/ufw/iptables/
	# The lab guest has no IPv6 network: keep ufw to IPv4 rules only.
	sed -i 's/^IPV6=yes/IPV6=no/' $(TARGET_DIR)/etc/default/ufw
	# Nothing may still contain a placeholder.
	! grep -rlE '#(CONFIG_PREFIX|STATE_PREFIX|PREFIX|IPTABLES_DIR|SHARE_DIR|VERSION)#' \
		$(TARGET_DIR)/usr/sbin/ufw $(TARGET_DIR)/lib/ufw $(TARGET_DIR)/etc/ufw \
		$(TARGET_DIR)/etc/default/ufw $(UFW_PYDIR)
endef

$(eval $(generic-package))
