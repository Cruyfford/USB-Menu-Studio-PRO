"""Original generated themes and combinations; existing IDs remain stable."""
import colorsys
EFFECTS=("none","glow","pulse","zoom","lightning","fire","ice","scan")
def extra_themes(base):
    out=[]
    families=("Aurora","Ember","Crystal","Noir")
    for i in range(76):
        name,bg,accent,style,layout=base[i%len(base)]
        group=i//len(base)
        rgb=tuple(int(accent[j:j+2],16)/255 for j in (1,3,5))
        h,s,v=colorsys.rgb_to_hsv(*rgb)
        rgb2=colorsys.hsv_to_rgb((h+.09*(group+1))%1,min(.93,max(.40,s)),min(1,.88+group*.04))
        ac="#"+''.join(f"{round(x*255):02x}" for x in rgb2)
        out.append((name+" - "+families[group],bg,ac,style,("bottom","left","right","ring")[(i+group)%4]))
    return out
def button_presets(styles,shapes):
    return [(s,h,"") for s in styles for h in shapes]+[("neon",h,c) for h,c in zip(shapes,("#ff6438","#64dfff","#a5ff78","#ff76de","#fbd35c","#9c83ff","#ffffff","#ff3758"))]
