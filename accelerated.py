"""Optional NumPy compositor. Importing GPT-paint never imports NumPy."""
def render_numpy(doc):
    import numpy as np
    count = doc.width*doc.height
    dst = np.zeros((count,4),dtype=np.uint8)
    for layer in doc.layers:
        if not layer["visible"]:
            continue
        src = np.frombuffer(bytes(layer["pixels"]),dtype=np.uint8).reshape(count,4)
        x,y = dst[:,:3].astype(float),src[:,:3].astype(float)
        opacity = layer["opacity"]
        if "mask" in layer:
            opacity = opacity*np.frombuffer(bytes(layer["mask"]),dtype=np.uint8)/255
        if "clip" in layer:
            other = next((l for l in doc.layers if l.get("id")==layer["clip"]),None)
            opacity = opacity*np.frombuffer(bytes(other["pixels"]),dtype=np.uint8)[3::4]/255 if other else 0
        s = (src[:,3]/255*opacity)[:,None]
        d = (dst[:,3]/255)[:,None]
        a = s+d*(1-s)
        mode = layer["mode"]
        if mode=="multiply":
            b = x*y/255
        elif mode=="screen":
            b = 255-(255-x)*(255-y)/255
        elif mode=="overlay":
            b = np.where(x<128,2*x*y/255,255-2*(255-x)*(255-y)/255)
        elif mode=="add":
            b = np.minimum(255,x+y)
        elif mode=="lighten":
            b = np.maximum(x,y)
        elif mode=="darken":
            b = np.minimum(x,y)
        elif mode=="difference":
            b = np.abs(x-y)
        else:
            b = y
        rgb = (s*((1-d)*y+d*b)+d*(1-s)*x)/np.where(a==0,1,a)
        dst[:,:3] = np.rint(rgb).clip(0,255).astype(np.uint8)
        dst[:,3] = np.rint(255*a[:,0]).astype(np.uint8)
    return dst.tobytes()
