"""Synthetic inputs drawn from geometric primitives. No personal images."""
from PIL import Image,ImageDraw
import io,math

def sample():
    for scene,(sky,sun,back,front) in enumerate([
        ('#ffa078','#ffe99c','#be5371','#351d46'),
        ('#a6e8ff','#fffbe9','#008e92','#052b43'),
        ('#c2afff','#eeff81','#8f65dd','#221638'),
        ('#eef7e8','#2135e8','#9b9ba6','#101928')]):
        for i in range(3 if scene!=3 else 2):
            im=Image.new('RGB',(720,540),sky)
            d=ImageDraw.Draw(im)
            y=110+scene*32
            x=520-scene*145+i*12
            d.ellipse((x-76,y-76,x+76,y+76),fill=sun)
            for n,c in enumerate([back,front]):
                line=[(a,340+90*n+60*math.cos(.009*a+scene+n*2)+20*math.sin(.022*a+scene)) for a in range(721)]
                d.polygon([(0,540)]+line+[(720,540)],fill=c)
            for a in range(7):
                xx=75+29*a+i*10
                yy=110+scene*15+12*math.cos(a)
                d.line([(xx-8,yy-5),(xx,yy),(xx+8,yy-6)],fill=front,width=3)
            if scene==3:
                im=Image.new('RGB',(400,760),'#e6ddff')
                d=ImageDraw.Draw(im)
                d.rounded_rectangle((25,80,375,665),24,'white')
                d.rectangle((53,132,300,158),fill=front)
                for k in range(5):
                    d.rectangle((53,245+k*47,308-k*11,256+k*47),fill=back)
                d.rounded_rectangle((53,543,345,606),18,'#baff32' if i else sun)
            b=io.BytesIO()
            im.save(b,'JPEG',quality=91)
            yield dict(screen=scene==3,t=1700000000+scene*50000+i,w=im.width,h=im.height,
                       bytes=len(b.getvalue()),url='',label=f'DEMO_{scene+1}{i+1}.jpg',protect=[]),b.getvalue()
