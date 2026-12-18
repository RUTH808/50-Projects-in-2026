"""Run the regression suite and retain its real result."""
from pathlib import Path
import subprocess,sys
root=Path(__file__).parent
p=subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-v'],cwd=root,
                 text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
out=root/'results';out.mkdir(exist_ok=True)
(out/'test_report.txt').write_text(p.stdout)
print(p.stdout)
raise SystemExit(p.returncode)
