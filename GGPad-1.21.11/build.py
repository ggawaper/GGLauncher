"""Build with the local GGLauncher Forge 61.0.8 libraries and JDK 21."""
from pathlib import Path
import os,subprocess,sys,zipfile
here=Path(__file__).resolve().parent
os.chdir(here)
sys.path.insert(0,str(here.parent))
from engine import launch_args,read
root=here.parent/"dist/portable"
pack=dict(version="1.21.11",installed="1.21.11-forge-61.0.8",component="java-runtime-delta")
args=launch_args(root,here,pack,dict(nick="Test",java="",uuid="0"*32,ram=2))
libs=args[args.index("-cp")+1].split(os.pathsep)
client=next(x for x in libs if x.endswith("61.0.8-client.jar"))
cp=os.pathsep.join(["build/access",*libs])
jdk=Path(os.environ["JAVA_HOME"])/"bin"
def run(tool,*args):
    subprocess.run([str(jdk/tool),*args],check=True)
run("java","-cp",cp,"CompileAccess.java",client)
for path in ("build/classes","build/libs","build/test"):
    Path(path).mkdir(exist_ok=True,parents=True)
run("javac","--release","21","-proc:none","-encoding","UTF-8","-cp",cp,"-d","build/classes",*Path("src/main/java").rglob("*.java"))
if "test" in sys.argv:
    cp="build/classes"+os.pathsep+"build/test"+os.pathsep+cp
    run("javac","-proc:none","-encoding","UTF-8","-cp",cp,"-d","build/test",*Path("src/test/java").rglob("*.java"))
    run("java","-cp",cp,"dev.ggpad.PadTest")
out="build/libs/GGPad-1.2.1-mc1.21.11.jar"
with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as jar:
    for folder in (Path("build/classes"),Path("src/main/resources")):
        for path in folder.rglob("*"):
            if path.is_file():
                jar.write(path,path.relative_to(folder).as_posix())
print(out)
