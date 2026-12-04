#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd -- "$root/server"
if ! rg -qx 'eula=true' eula.txt; then
    printf '%s\n' 'The Minecraft server requires acceptance of https://www.minecraft.net/en-us/eula in server/eula.txt.' >&2
    exit 1
fi
java=( "$root"/runtime/jdk-21*-jre/bin/java )
if [[ ${#java[@]} -ne 1 || ! -x "${java[0]}" ]]; then
    printf '%s\n' 'Expected one Java 21 runtime in the experiment runtime directory.' >&2
    exit 1
fi
exec "${java[0]}" -Xms1G -Xmx3G -jar server.jar nogui
