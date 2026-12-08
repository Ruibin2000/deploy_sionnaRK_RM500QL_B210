#!/usr/bin/env python3
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
r=ROOT/'tools/local'
p=r/'usr/bin/libtoolize'
s=p.read_text()
for orig,new in [('/usr/share/libtool/build-aux',str(r/'usr/share/libtool/build-aux')),('/usr/share/libtool',str(r/'usr/share/libtool')),('/usr/share/aclocal',str(r/'usr/share/aclocal'))]:
    s=s.replace('"'+orig+'"','"'+new+'"')
p.write_text(s)
pc=r/'usr/lib/aarch64-linux-gnu/pkgconfig'
for p in pc.glob('*.pc'):
    s=p.read_text()
    if str(r) not in s: p.write_text(s.replace('/usr',str(r/'usr')))
for name in ['blas','lapack']:
    p=pc/(name+'.pc')
    if not p.exists(): p.symlink_to(name+'-netlib.pc')
lib=r/'usr/lib/aarch64-linux-gnu'
for name in ['libcap.so.2','libblas.so.3','liblapack.so.3']:
    dest=lib/name; src=Path('/usr/lib/aarch64-linux-gnu')/name
    if not dest.exists() and src.exists(): dest.symlink_to(src)
for name in ['libblas.so','liblapack.so']:
    dest=lib/name
    if not dest.exists():
        if dest.is_symlink(): dest.unlink()
        dest.symlink_to(name+'.3')
