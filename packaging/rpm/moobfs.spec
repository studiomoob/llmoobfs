# SPDX-License-Identifier: GPL-2.0-only
# moobfs-dkms and moobfs-tools as RPM packages for Fedora and openSUSE (ADR-0056, proposed;
# journal 0355). The same two packages as packaging/debian/ (ADR-0028): DKMS sources of the layer
# module, built on the user's host for the kernels of scripts/supported-kernels only, and the
# user-space tools. Built by scripts/build-rpms.sh from `git archive` of a tag; COPR and OBS would
# take this file and the same tarball.
#
# The dkms.conf is packaging/debian/moobfs-dkms.dkms.in of the source, with the same
# BUILD_EXCLUSIVE_KERNEL written from the same list as debian/rules does, so the .deb and the .rpm
# cannot disagree on the kernels DKMS builds for.

# no -debuginfo or -debugsource packages, as no -dbgsym on Debian (ADR-0028)
%global debug_package %{nil}

Name:           moobfs
Version:        0.8.0
Release:        1%{?dist}
Summary:        MoobFS stacked filesystem with typed attributes (experimental)
License:        GPL-2.0-only
URL:            https://github.com/studiomoob/llmoobfs
Source0:        %{name}-%{version}.tar.gz

BuildRequires:  gcc
BuildRequires:  make

%description
MoobFS is a stacking Linux filesystem that keeps an index of the typed user.moob.*
attributes of each directory domain and answers queries from it. Experimental research
software, for disposable test hosts only.

%package dkms
Summary:        MoobFS layer module as DKMS sources (experimental)
BuildArch:      noarch
Requires:       dkms
Requires:       gcc
Requires:       make
# Fedora's dkms requires kernel-devel-matched itself; openSUSE's does not
%if 0%{?suse_version}
Recommends:     kernel-default-devel
%endif

%description dkms
Sources of moobfs_layer, a stacking Linux filesystem that keeps an index of the typed
user.moob.* attributes of each directory domain and answers queries from it. DKMS builds the
module only for the kernel releases the project tests (BUILD_EXCLUSIVE_KERNEL) and signs it
with the DKMS machine owner key when the kernel supports module signing.

Experimental research software, for disposable test hosts only.

%package tools
Summary:        MoobFS user-space tools (experimental)
Recommends:     %{name}-dkms = %{version}-%{release}

%description tools
moobfs (query and inspect a mount), moobfs-attr (typed attributes), moobfs-check (consistency
check of a lower directory) and moobfs-index (user-space index of a domain), with their manual
pages.

Experimental research software, for disposable test hosts only.

%prep
%autosetup -n %{name}-%{version}

%build
# One alternative per listed release, dots and plus signs escaped; the '*' of a series entry
# (ADR-0036) stands for one or more digits: the same transformation as packaging/debian/rules.
kernels=$(grep -v '^#' scripts/supported-kernels | sed 's/[.+]/\\&/g; s/\*/[0-9]+/g' | paste -sd '|' -)
test -n "$kernels"
K=$kernels awk '{ i = index($0, "@KERNELS@"); if (i) $0 = substr($0, 1, i - 1) ENVIRON["K"] substr($0, i + 9); print }' \
	packaging/debian/moobfs-dkms.dkms.in | sed 's/#MODULE_VERSION#/%{version}/' >dkms.conf
grep -q '^BUILD_EXCLUSIVE_KERNEL="^(.*)\$"$' dkms.conf
%make_build attr-tools BUILD=build/rpm CFLAGS="%{optflags}" LDFLAGS="%{?build_ldflags}"

%install
src=%{buildroot}%{_usrsrc}/%{name}-%{version}
install -d %{buildroot}%{_bindir} %{buildroot}%{_mandir}/man1 %{buildroot}%{_datadir}/moobfs
for t in moobfs moobfs-attr moobfs-check moobfs-index; do
	install -m 0755 build/rpm/$t %{buildroot}%{_bindir}/$t
	install -m 0644 man/$t.1 %{buildroot}%{_mandir}/man1/$t.1
done
# the list `moobfs mount` checks the running kernel against (ADR-0035)
install -m 0644 scripts/supported-kernels %{buildroot}%{_datadir}/moobfs/supported-kernels
install -d $src/layer $src/include $src/common
install -m 0644 layer/*.c layer/*.h layer/Makefile $src/layer/
install -m 0644 include/*.h $src/include/
install -m 0644 common/attr.c $src/common/
install -m 0644 dkms.conf $src/dkms.conf

%pre dkms
# A copy left by `make install` (scripts/install.sh) would sit next to the DKMS one under
# updates/, and depmod would pick one of them silently. Refuse until it is removed (ADR-0028).
for f in /lib/modules/*/updates/moobfs/moobfs_layer.ko; do
	if [ -e "$f" ] || [ -L "$f" ]; then
		echo "moobfs-dkms: $f was installed by make install; run make uninstall first" >&2
		exit 1
	fi
done

%post dkms
# As Debian's dh_dkms: add the tree, then DKMS's own common.postinst builds and installs for the
# running and the newest installed kernel and reports exit 77 (a kernel outside
# BUILD_EXCLUSIVE_KERNEL) as not built. --rpm_safe_upgrade keeps the %%preun of the package being
# replaced from removing a tree of the same version (openzfs's zfs-dkms.spec does the same).
dkms add -m %{name} -v %{version} --rpm_safe_upgrade >/dev/null 2>&1 || :
if [ -x %{_prefix}/lib/dkms/common.postinst ]; then
	%{_prefix}/lib/dkms/common.postinst %{name} %{version} || :
else
	dkms install -m %{name} -v %{version} || :
fi

%preun dkms
dkms remove -m %{name} -v %{version} --all --rpm_safe_upgrade >/dev/null 2>&1 || :

%files dkms
%license LICENSE
%{_usrsrc}/%{name}-%{version}

%files tools
%license LICENSE
%{_bindir}/moobfs
%{_bindir}/moobfs-attr
%{_bindir}/moobfs-check
%{_bindir}/moobfs-index
%{_mandir}/man1/moobfs.1*
%{_mandir}/man1/moobfs-attr.1*
%{_mandir}/man1/moobfs-check.1*
%{_mandir}/man1/moobfs-index.1*
%dir %{_datadir}/moobfs
%{_datadir}/moobfs/supported-kernels

%changelog
* Mon Dec 21 2026 MoobFS maintainers - 0.8.0-1
- Version 0.8.0, the module version on main since pull request 250 (journal 0363), for the
  tag v0.8.0-experimental.

* Fri Dec 18 2026 MoobFS maintainers <claudio@studiomoob.com> - 0.7.0-1
- First RPM packaging of tag v0.7.0-experimental (ADR-0056, journal 0355).
