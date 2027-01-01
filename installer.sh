#!/usr/bin/env bash
# Installe ou met à jour Dépoli Capture pour l'utilisateur courant, sans droits d'administration.
#   ./installer.sh             installe ou met à jour
#   ./installer.sh --touche    de même, et donne Impr. écran à Dépoli Capture, seule ou avec Maj,
#                              Ctrl, Ctrl+Maj (Cinnamon)
#   ./installer.sh --retirer   rend ces touches, puis liste ce qui a été posé, sans rien supprimer
# Dossier : DEPOLI_CAPTURE_APP, sinon celui de l'installation en place, sinon ~/.local/share/depoli-capture.
#
# Dossier d'installation : versions/<n>/, courante -> versions/<n>. La nouvelle version est essayée à
# côté, puis « courante » bascule d'un seul renommage.
set -euo pipefail

echec() { printf '%b\n' "$*" >&2; exit 1; }

retirer='' touche=''
for option in "$@"; do
    case $option in
        --retirer) retirer=1 ;;
        --touche) touche=1 ;;
        *) echec "Option inconnue : $option" ;;
    esac
done

ici=$(cd "$(dirname "$0")" && pwd)
: "${HOME:?}"
python=/usr/bin/python3
donnees=${XDG_DATA_HOME:-$HOME/.local/share}
commande=$HOME/.local/bin/depoli-capture
lanceur=$donnees/applications/depoli-capture.desktop
icone=$donnees/icons/hicolor/scalable/apps/depoli-capture.svg
marque=.installe-par-depoli-capture

posee=
if [ -e "$commande" ] || [ -L "$commande" ]; then
    posee=$(sed -n 's/^# depoli-capture-app=//p' "$commande" 2>/dev/null | head -n 1) || true
    [ -n "$posee" ] || echec "Commande déjà présente, non posée par ce script : $commande"
fi
app=${DEPOLI_CAPTURE_APP:-${posee:-$donnees/depoli-capture}}
app=$(realpath -m -- "$app")
case $app in
    / | "$(realpath -m -- "$HOME")" | *$'\n'*) echec "Dossier d'installation refusé : $app" ;;
esac
if [ -e "$app" ] && [ ! -e "$app/$marque" ]; then
    { [ -d "$app" ] && [ -z "$(ls -A "$app")" ]; } || echec "Dossier déjà présent, non créé par ce script : $app"
fi

regler_touche() (
    cd "$1"
    unset PYTHONPATH PYTHONHOME
    "$python" -B -m depoli_capture.touche "${@:2}"
)

if [ -n "$retirer" ]; then
    [ -e "$app/$marque" ] || echec "Aucune installation dans $app"
    regler_touche "$ici" rendre
    echo "Rien n'est supprimé par ce script. À effacer pour retirer Dépoli Capture :"
    liste=("$app")
    [ "$posee" != "$app" ] || liste+=("$commande" "$lanceur" "$icone")
    for chemin in "${liste[@]}"; do
        [ ! -e "$chemin" ] || echo "  $chemin"
    done
    echo "Réglages, à effacer seulement pour repartir de zéro : ${XDG_CONFIG_HOME:-$HOME/.config}/depoli-capture"
    exit 0
fi

# ce qui manque, avant de toucher à quoi que ce soit
essai='
import sys
manque = []
if sys.version_info < (3, 10):
    sys.exit("Python 3.10 ou plus")
try:
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
except (ImportError, ValueError):
    manque += ["python3-gi", "gir1.2-gtk-3.0"]
try:
    import cairo
    import gi._gi_cairo
except ImportError:
    manque += ["python3-gi-cairo"]
try:
    import PIL
except ImportError:
    manque += ["python3-pil"]
print(*manque)'
[ -x "$python" ] || echec "Manque : $python"
manque=$("$python" -I -c "$essai") || echec "Python trop ancien"
[ -z "$manque" ] || echec "Manque : $manque\nÀ lancer : sudo apt install $manque"

mkdir -p "$app/versions"
touch "$app/$marque"
exec 9>"$app/.verrou"
flock -n 9 || echec "Une installation est déjà en cours dans $app"

neuve=$(mktemp -d "$app/versions/XXXXXX")
chmod 755 "$neuve"
trap 'exit 130' INT TERM HUP
trap '[ $? -eq 0 ] || echo "Version en place inchangée. Essai abandonné, à effacer : $neuve" >&2' EXIT
contenu=(depoli-capture depoli_capture LICENSE)
if [ -e "$ici/.git" ] && command -v git >/dev/null; then
    git -C "$ici" archive HEAD "${contenu[@]}" | tar -x -C "$neuve"    # la version commitée
else
    tar -C "$ici" --exclude=__pycache__ -cf - "${contenu[@]}" | tar -x -C "$neuve"
fi
"$python" -m compileall -q "$neuve/depoli_capture" || echec "Essai de la nouvelle version échoué"
version=$("$python" "$neuve/depoli-capture" --version) || echec "Essai de la nouvelle version échoué"

ln -sfn "versions/${neuve##*/}" "$app/courante.neuf"
mv -T "$app/courante.neuf" "$app/courante"
trap - EXIT

mkdir -p "$(dirname "$commande")" "$(dirname "$lanceur")" "$(dirname "$icone")"
cite=$(printf '%s' "$app/courante/depoli-capture" | sed "s/'/'\\\\''/g")
cat > "$commande.neuf" <<FIN
#!/bin/sh
# depoli-capture-app=$app
exec $python '$cite' "\$@"
FIN
chmod 755 "$commande.neuf"
mv -f "$commande.neuf" "$commande"
cp "$neuve/depoli_capture/icones/depoli-capture.svg" "$icone"

# Exec : guillemets seulement si le chemin l'exige
executer=${commande//%/%%}
reserves=$'[ \t"\'\\\\><~|&;$*?#()`]'
if [[ $commande =~ $reserves ]]; then
    executer=\"$(printf '%s' "$executer" | sed -e 's/[\\"`$]/\\&/g' -e 's/\\/\\\\/g')\"
fi
cat > "$lanceur" <<FIN
[Desktop Entry]
Type=Application
Name=Dépoli Capture
GenericName=Capture d'écran
Exec=$executer
Icon=depoli-capture
Terminal=false
Categories=Graphics;
Keywords=capture;écran;screenshot;
StartupNotify=false
StartupWMClass=depoli-capture
Actions=ecran;tout;

[Desktop Action ecran]
Name=Écran sous la souris
Exec=$executer --ecran

[Desktop Action tout]
Name=Tous les écrans
Exec=$executer --tout
FIN
if command -v desktop-file-validate >/dev/null; then desktop-file-validate "$lanceur" || true; fi
update-desktop-database -q "$donnees/applications" 2>/dev/null || true
[ ! -e "$donnees/icons/hicolor/icon-theme.cache" ] \
    || gtk-update-icon-cache -qtf "$donnees/icons/hicolor" 2>/dev/null || true

echo "Dépoli Capture $version installé dans $app"
if [ -n "$touche" ]; then
    regler_touche "$neuve" prendre "$(printf '%q' "$commande")"
fi

restes=()
for v in "$app/versions"/*; do
    [ "$v" = "$neuve" ] || restes+=("$v")
done
if [ ${#restes[@]} -gt 0 ]; then
    echo "Versions précédentes, à effacer :"
    printf '  %s\n' "${restes[@]}"
fi
