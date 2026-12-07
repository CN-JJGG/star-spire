"""从作者 exe 的 PE 资源里导出多尺寸 .ico（RT_ICON 全是 PNG 压缩帧，按 PNG 原样写入 ICO）。"""
import struct, sys, os
def u16(b,o): return struct.unpack_from("<H",b,o)[0]
def u32(b,o): return struct.unpack_from("<I",b,o)[0]
def main(src,out):
    data=open(src,"rb").read()
    pe=u32(data,0x3C); nsec=u16(data,pe+6); opt=pe+24; magic=u16(data,opt)
    dd=opt+(112 if magic==0x20b else 96); res_rva=u32(data,dd+16)
    sec=opt+u16(data,pe+20); sections=[]
    for i in range(nsec):
        s=sec+i*40; sections.append((u32(data,s+12),u32(data,s+8),u32(data,s+20),u32(data,s+16)))
    def r2o(rva):
        for va,vs,raw,rs in sections:
            if va<=rva<va+max(vs,rs): return raw+(rva-va)
    base=r2o(res_rva)
    res=[]
    def walk(off,path):
        nn=u16(data,off+12); idn=u16(data,off+14)
        for i in range(nn+idn):
            e=off+16+i*8; name=u32(data,e); sub=u32(data,e+4)
            ident=name if (name & 0x80000000)==0 else None
            child=base+(sub & 0x7FFFFFFF)
            if sub & 0x80000000: walk(child,path+[ident])
            else: res.append((path+[ident],u32(data,child),u32(data,child+4)))
    walk(base,[])
    icons={r[0][1]:(r[1],r[2]) for r in res if len(r[0])==3 and r[0][0]==3}
    grp=[r for r in res if len(r[0])==3 and r[0][0]==14][0]
    goff=r2o(grp[1]); g=data[goff:goff+grp[2]]
    n=u16(g,4); entries=[]; blobs=[]
    for i in range(n):
        e=6+i*14
        w,h,cc,res_,pl,bits,bsize,iid=struct.unpack_from("<BBBBHHIH",g,e)
        rva,size=icons[iid]; off=r2o(rva); blob=data[off:off+size]
        assert blob[:8]==b"\x89PNG\r\n\x1a\n", "frame %d not PNG" % iid
        entries.append((w,h,cc,res_,pl,bits,len(blob))); blobs.append(blob)
    off=6+16*len(entries); dirs=b""
    for (w,h,cc,res_,pl,bits,size),blob in zip(entries,blobs):
        dirs+=struct.pack("<BBBBHHII",w,h,cc,res_,pl,32,size,off); off+=size
    os.makedirs(os.path.dirname(out) or ".",exist_ok=True)
    open(out,"wb").write(struct.pack("<HHH",0,1,len(entries))+dirs+b"".join(blobs))
    print("ICO_OK frames=%d bytes=%d sizes=%s" % (len(entries), os.path.getsize(out), [(w or 256) for w,_,_,_,_,_,_ in entries]))
    return 0
if __name__=="__main__": sys.exit(main(sys.argv[1],sys.argv[2]))