#!/usr/bin/env bash
# Rebuild the entire Serendip dataset and site from the source PDFs.
# The PDFs are expected in pipeline/_raw/ (see volumes.py; never committed).
# Usage:  ./run_all.sh            # all volumes in volumes.ORDER
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
VOLS="${SERENDIP_VOLUMES:-I,II}"
for V in ${VOLS//,/ }; do
  echo "== Tome $V"
  echo "1/7 extract";   python3 -I "$DIR/01_extract.py"  "$V"
  echo "2/7 segment";   python3 -I "$DIR/02_segment.py"  "$V"
  echo "3/7 chapters";  python3 -I "$DIR/03_chapters.py" "$V"
done
# Tome III.2 Addenda et corrigenda (needs every volume's stage-2 sigla)
echo "3b addenda";  python3 -I "$DIR/03b_addenda.py"
echo "3c chroniques"; python3 -I "$DIR/03c_chroniques.py"
echo "3d tome V";    python3 -I "$DIR/03d_tome5.py"
echo "3e chronique VII"; python3 -I "$DIR/03e_chronique7.py"
echo "4/7 parse";     python3 -I "$DIR/04_parse.py"
echo "5/7 authority"; python3 -I "$DIR/05_authority.py"
echo "6/7 assemble";  python3 -I "$DIR/06_assemble.py"
echo "6b libraries"; python3 -I "$DIR/06b_libraries.py"
echo "6c tome V libraries"; python3 -I "$DIR/06c_tome5_libraries.py"
echo "7/7 site";      python3 -I "$DIR/07_site.py"
echo "export TM";     python3 -I "$DIR/export_trismegistos.py"
echo "TM review";     python3 -I "$DIR/make_tm_review.py"
echo "Done. Serve ./site over http (e.g. python3 -m http.server --directory site 8731)."
