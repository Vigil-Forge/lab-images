################################################################################
#
# netcat-openbsd-musl: Buildroot's netcat-openbsd, allowed on musl
#
################################################################################

NETCAT_OPENBSD_MUSL_VERSION = 1.234
NETCAT_OPENBSD_MUSL_SOURCE = netcat-openbsd_$(NETCAT_OPENBSD_MUSL_VERSION).orig.tar.gz
NETCAT_OPENBSD_MUSL_PATCH = netcat-openbsd_$(NETCAT_OPENBSD_MUSL_VERSION)-1.debian.tar.xz
NETCAT_OPENBSD_MUSL_SITE = https://snapshot.debian.org/archive/debian/20251023T202923Z/pool/main/n/netcat-openbsd
NETCAT_OPENBSD_MUSL_LICENSE = BSD-3-Clause
NETCAT_OPENBSD_MUSL_LICENSE_FILES = netcat.c
# busybox first, so this nc replaces BusyBox's /usr/bin/nc
NETCAT_OPENBSD_MUSL_DEPENDENCIES = host-pkgconf libbsd busybox

define NETCAT_OPENBSD_MUSL_APPLY_DEBIAN_PATCHES
	if [ -d $(@D)/debian/patches ]; then \
		$(APPLY_PATCHES) $(@D) $(@D)/debian/patches *.dpatch; \
	fi
endef
NETCAT_OPENBSD_MUSL_POST_PATCH_HOOKS += NETCAT_OPENBSD_MUSL_APPLY_DEBIAN_PATCHES

# musl has no b64_ntop() (glibc's libresolv does): add our own, after the
# Debian patches, without touching the upstream sources otherwise.
define NETCAT_OPENBSD_MUSL_ADD_B64_NTOP
	cp $(NETCAT_OPENBSD_MUSL_PKGDIR)/b64_ntop.c $(@D)/b64_ntop.c
	sed -i 's/^SRCS=\(.*\)$$/SRCS=\1 b64_ntop.c/' $(@D)/Makefile
	sed -i 's|^#include <resolv.h>$$|#include <resolv.h>\nint b64_ntop(unsigned char const *, size_t, char *, size_t);|' $(@D)/socks.c
endef
NETCAT_OPENBSD_MUSL_POST_PATCH_HOOKS += NETCAT_OPENBSD_MUSL_ADD_B64_NTOP

define NETCAT_OPENBSD_MUSL_BUILD_CMDS
	$(TARGET_MAKE_ENV) $(MAKE) $(TARGET_CONFIGURE_OPTS) -C $(@D)
endef

define NETCAT_OPENBSD_MUSL_INSTALL_TARGET_CMDS
	rm -f $(TARGET_DIR)/usr/bin/nc
	$(INSTALL) -m 755 -D $(@D)/nc $(TARGET_DIR)/usr/bin/nc
endef

$(eval $(generic-package))
