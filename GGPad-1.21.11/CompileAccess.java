import java.nio.file.*;
import java.util.jar.*;
import org.objectweb.asm.*;

// Only compiler classpath stubs. Forge applies the same access rules at runtime.
class CompileAccess {
    public static void main(String[] args) throws Exception {
        try(var jar = new JarFile(args[0])) {
            for(String rule:Files.readAllLines(Path.of("src/main/resources/META-INF/accesstransformer.cfg"))) {
                if(!rule.startsWith("public ")) continue;
                String[] parts=rule.split(" ");
                String name=parts[1].replace('.','/')+".class";
                Path dest=Path.of("build/access",name);
                Files.createDirectories(dest.getParent());
                byte[] original=Files.exists(dest)?Files.readAllBytes(dest):jar.getInputStream(jar.getEntry(name)).readAllBytes();
                ClassWriter writer=new ClassWriter(0);
                new ClassReader(original).accept(new ClassVisitor(Opcodes.ASM9,writer) {
                    int expose(int a,String id){return id.equals(parts[2])? (a & ~6)|1 : a;}
                    public FieldVisitor visitField(int a,String n,String d,String s,Object v){
                        return super.visitField(expose(a,n),n,d,s,v);
                    }
                    public MethodVisitor visitMethod(int a,String n,String d,String s,String[] e){
                        return super.visitMethod(expose(a,n+d),n,d,s,e);
                    }
                },0);
                Files.write(dest,writer.toByteArray());
            }
        }
    }
}
