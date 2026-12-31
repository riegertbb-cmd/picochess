#!/bin/sh
# restore-engines-from-backup.sh - Restore engine directories from backup
# POSIX-compliant companion to move-engines-to-backup.sh
#
# Run this as a normal user - not root
#

DEFAULT_ARCH=$(uname -m)
REPO_DIR=${REPO_DIR:-/opt/picochess}
INSTALL_USER="${SUDO_USER:-${USER:-}}"
if [ -z "$INSTALL_USER" ] || [ "$INSTALL_USER" = "root" ]; then
    INSTALL_USER=$(logname 2>/dev/null || true)
fi
if [ -z "$INSTALL_USER" ] || [ "$INSTALL_USER" = "root" ]; then
    INSTALL_USER=$(id -un 2>/dev/null || true)
fi
if [ -z "$INSTALL_USER" ] || [ "$INSTALL_USER" = "root" ]; then
    if getent passwd pi >/dev/null 2>&1; then
        INSTALL_USER="pi"
        echo "Warning: using fallback install user 'pi'." >&2
    else
        echo "Error: could not determine non-root install user. Set INSTALL_USER and retry." >&2
        exit 1
    fi
fi
INSTALL_USER_HOME=${HOME:-$(getent passwd "$INSTALL_USER" | cut -d: -f6)}
if [ -z "$INSTALL_USER_HOME" ]; then
    echo "Error: could not determine home directory for $INSTALL_USER." >&2
    exit 1
fi
BACKUP_ROOT="$INSTALL_USER_HOME/pico_backups/current/engines_backup"

KEEP_ROMS="$(dirname -- "$0")/keep_roms.py"

if [ ! -d "$REPO_DIR" ]; then
    echo "Repository directory $REPO_DIR does not exist." 1>&2
    exit 1
fi

usage() {
    echo "Usage: $0 {arch [ARCH]|lc0|mame|roms|rodent3|rodent4|script|pgn_audio|all [ARCH]}" 1>&2
    exit 1
}

restore_arch() {
    ARCH_NAME=$1
    if [ -z "$ARCH_NAME" ]; then
        ARCH_NAME=$DEFAULT_ARCH
    fi

    if [ -d "$BACKUP_ROOT/$ARCH_NAME" ]; then
        echo "Restoring engines/$ARCH_NAME from backup..."
        rm -rf "$REPO_DIR/engines/$ARCH_NAME"
        mkdir -p "$REPO_DIR/engines" || exit 1
        cp -R "$BACKUP_ROOT/$ARCH_NAME" "$REPO_DIR/engines/" || exit 1
    else
        echo "No backup available for engines/$ARCH_NAME" 1>&2
        return 1
    fi
}

restore_lc0() {
    if [ -d "$BACKUP_ROOT/lc0_weights" ]; then
        echo "Restoring engines/lc0_weights from backup..."
        rm -rf "$REPO_DIR/engines/lc0_weights"
        mkdir -p "$REPO_DIR/engines" || exit 1
        cp -R "$BACKUP_ROOT/lc0_weights" "$REPO_DIR/engines/" || exit 1
    else
        echo "No backup available for engines/lc0_weights" 1>&2
        return 1
    fi
}

restore_mame() {
    if [ -d "$BACKUP_ROOT/mame_emulation" ]; then
        echo "Restoring engines/mame_emulation from backup..."
        mkdir -p "$REPO_DIR/engines" || exit 1
        # fork: build the folder beside the old one, so that a copy that breaks off
        # replaces nothing. The ROMs that are there now come first and win over the
        # backup's. The old folder is only deleted when the new one is in its place.
        NEW_MAME="$REPO_DIR/engines/.mame_emulation.restore"
        OLD_MAME="$REPO_DIR/engines/mame_emulation"
        ASIDE="$REPO_DIR/engines/.mame_emulation.old"
        # left behind by a power cut between the two renames below
        if [ -d "$ASIDE" ] && [ ! -e "$OLD_MAME" ]; then
            mv "$ASIDE" "$OLD_MAME" || return 1
        fi
        rm -rf "$NEW_MAME" "$ASIDE"
        cp -R "$BACKUP_ROOT/mame_emulation" "$NEW_MAME" || { rm -rf "$NEW_MAME"; return 1; }
        if [ -e "$OLD_MAME/roms" ] || [ -L "$OLD_MAME/roms" ]; then
            rm -rf "$NEW_MAME/roms"
            python3 "$KEEP_ROMS" "$OLD_MAME/roms" "$NEW_MAME/roms" || { rm -rf "$NEW_MAME"; return 1; }
            BACKUP_ROMS="$BACKUP_ROOT/mame_emulation/roms"
            if [ -d "$BACKUP_ROMS" ] || [ -L "$BACKUP_ROMS" ]; then
                python3 "$KEEP_ROMS" "$BACKUP_ROMS" "$NEW_MAME/roms" || { rm -rf "$NEW_MAME"; return 1; }
            fi
        fi
        sync
        if [ -e "$OLD_MAME" ]; then
            mv "$OLD_MAME" "$ASIDE" || return 1
        fi
        mv "$NEW_MAME" "$OLD_MAME" || return 1
        rm -rf "$ASIDE"
    else
        echo "No backup available for engines/mame_emulation" 1>&2
        return 1
    fi
}

# fork: only the ROMs, into an installed MAME, without replacing a file that is there.
# A backup without MAME follows one with it after a small installation, so the
# earlier backups that move-engines-to-backup.sh retains count as well, the newest first.
restore_roms() {
    NEW_ROMS="$REPO_DIR/engines/mame_emulation/roms"
    ROM_BACKUPS=$(ls -dt "$BACKUP_ROOT".*.previous 2>/dev/null)
    FOUND_ROMS=
    OLD_IFS=$IFS
    IFS='
'
    for ROM_BACKUP in "$BACKUP_ROOT" $ROM_BACKUPS; do
        IFS=$OLD_IFS
        OLD_ROMS="$ROM_BACKUP/mame_emulation/roms"
        if [ ! -d "$OLD_ROMS" ] && [ ! -L "$OLD_ROMS" ]; then
            continue
        fi
        if [ ! -f "$REPO_DIR/engines/mame_emulation/mess" ]; then
            echo "MAME is not installed. The ROMs stay in $OLD_ROMS" 1>&2
            return 1
        fi
        [ -n "$FOUND_ROMS" ] || echo "Restoring ROMs from backup..."
        FOUND_ROMS=1
        python3 "$KEEP_ROMS" "$OLD_ROMS" "$NEW_ROMS" || return 1
    done
    IFS=$OLD_IFS
    [ -n "$FOUND_ROMS" ] || echo "No ROMs in the backup."
}

restore_rodent3() {
    if [ -d "$BACKUP_ROOT/rodent3" ]; then
        echo "Restoring engines/rodent3 from backup..."
        rm -rf "$REPO_DIR/engines/rodent3"
        mkdir -p "$REPO_DIR/engines" || exit 1
        cp -R "$BACKUP_ROOT/rodent3" "$REPO_DIR/engines/" || exit 1
    else
        echo "No backup available for engines/rodent3" 1>&2
        return 1
    fi
}

restore_rodent4() {
    if [ -d "$BACKUP_ROOT/rodent4" ]; then
        echo "Restoring engines/rodent4 from backup..."
        rm -rf "$REPO_DIR/engines/rodent4"
        mkdir -p "$REPO_DIR/engines" || exit 1
        cp -R "$BACKUP_ROOT/rodent4" "$REPO_DIR/engines/" || exit 1
    else
        echo "No backup available for engines/rodent4" 1>&2
        return 1
    fi
}

restore_script_engines() {
    if [ -d "$BACKUP_ROOT/script_engines" ]; then
        echo "Restoring engines/script_engines from backup..."
        rm -rf "$REPO_DIR/engines/script_engines"
        mkdir -p "$REPO_DIR/engines" || exit 1
        cp -R "$BACKUP_ROOT/script_engines" "$REPO_DIR/engines/" || exit 1
    else
        echo "No backup available for engines/script_engines" 1>&2
        return 1
    fi
}

restore_pgn_audio() {
    if [ -d "$BACKUP_ROOT/pgn_engine/pgn_audio" ]; then
        echo "Restoring engines/pgn_engine/pgn_audio from backup..."
        rm -rf "$REPO_DIR/engines/pgn_engine/pgn_audio"
        mkdir -p "$REPO_DIR/engines/pgn_engine" || exit 1
        cp -R "$BACKUP_ROOT/pgn_engine/pgn_audio" "$REPO_DIR/engines/pgn_engine/" || exit 1
    else
        echo "No backup available for engines/pgn_engine/pgn_audio" 1>&2
        return 1
    fi
}

if [ $# -eq 0 ]; then
    ACTION="all"
else
    ACTION=$1
    shift
fi

case $ACTION in
    arch)
        ARCH_VALUE=$1
        restore_arch "$ARCH_VALUE" || exit 1
        ;;
    lc0)
        restore_lc0 || exit 1
        ;;
    mame)
        restore_mame || exit 1
        ;;
    roms)
        restore_roms || exit 1
        ;;
    rodent3)
        restore_rodent3 || exit 1
        ;;
    rodent4)
        restore_rodent4 || exit 1
        ;;
    script)
        restore_script_engines || exit 1
        ;;
    pgn_audio)
        restore_pgn_audio || exit 1
        ;;
    all)
        ARCH_VALUE=$1
        STATUS=0
        restore_arch "$ARCH_VALUE" || STATUS=1
        # Older backups have no manifest. Only the architecture is mandatory.
        # Explicit single-resource restores still fail for missing backups.
        for name in lc0_weights mame_emulation rodent3 rodent4 script_engines pgn_engine/pgn_audio; do
            [ -e "$BACKUP_ROOT/$name" ] || [ -L "$BACKUP_ROOT/$name" ] || continue
            case "$name" in
                lc0_weights) restore_lc0 ;;
                mame_emulation) restore_mame ;;
                rodent3) restore_rodent3 ;;
                rodent4) restore_rodent4 ;;
                script_engines) restore_script_engines ;;
                pgn_engine/pgn_audio) restore_pgn_audio ;;
            esac || STATUS=1
        done
        exit $STATUS
        ;;
    *)
        usage
        ;;
esac

exit 0
