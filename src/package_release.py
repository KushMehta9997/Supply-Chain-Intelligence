"""Assemble a conservative GitHub-ready package; exclude all embedded data and credentials."""
from pathlib import Path
import re,zipfile,json
ROOT=Path(__file__).resolve().parents[1]
out=ROOT/"github-ready.zip"
specific=[ROOT/"README.md",ROOT/"requirements.txt",ROOT/".gitignore",ROOT/"data/README.md",ROOT/"powerbi/measures.dax",
          ROOT/"outputs/model_metrics.json",ROOT/"outputs/data_quality.json",ROOT/"outputs/eda.png"]
paths=specific+list((ROOT/"src").glob("*.py"))+list((ROOT/"sql").glob("*.sql"))+list((ROOT/"tests").glob("*.py"))
paths+=list((ROOT/"outputs/dashboard").glob("*.png"))
r=ROOT/"powerbi/report"
paths+=list(r.glob("*.pbip"))
paths += [p for p in (r/"Supply Chain Intelligence.Report").rglob("*") if p.is_file() and ".pbi" not in p.parts]
patterns={
 "embedded connection password":r"postgres(?:ql)?(?:\+\w+)?://[^\s:/@]+:[^\s/@]+@",
 "token/private key":r"(?:gh[pousr]_[a-zA-Z0-9]{20,}|github_pat_[a-zA-Z0-9_]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[A-Z0-9]{16})"
}
# The literal pattern definitions in this packaging script are not credentials.
for p in paths:
    if not p.is_file(): raise FileNotFoundError(p)
    if p.name=="package_release.py": continue
    if p.suffix.lower() not in (".png",):
        s=p.read_text(encoding="utf-8-sig")
        for name,pattern in patterns.items():
            if re.search(pattern,s): raise ValueError(f"{name}: {p.relative_to(ROOT)}")
with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED,compresslevel=7) as z:
    for p in sorted(set(paths)):
        z.write(p,p.relative_to(ROOT).as_posix())
with zipfile.ZipFile(out) as z:
    assert z.testzip() is None
    assert not any(n.endswith((".pbix",".csv",".tmdl")) for n in z.namelist())
    assert not any("/.pbi/" in n or "/.venv/" in n or n.startswith("models/") for n in z.namelist())
    print(f"{len(z.namelist())} audited files; {out.stat().st_size:,} bytes.")

