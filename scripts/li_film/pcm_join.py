"""Write four exact 8-bit 4:2:0 pictures as H.264 High I_PCM IDR slices."""
import numpy as np
import subprocess as sp

def ue(v):
 b=bin(v+1)[2:];return '0'*(len(b)-1)+b

def pack(s):
 s+='0'*(-len(s)%8);return int(s,2).to_bytes(len(s)//8,'big')

def nal(kind,data):
 out=bytearray(b'\0\0\0\1');out.append(kind);zeros=0
 for v in data:
  if zeros==2 and v<4:out.append(3);zeros=0
  out.append(v);zeros=zeros+1 if v==0 else 0
 return out

def encode(source,dest):
 raw=sp.check_output(['ffmpeg','-v','error','-ss','72','-i',str(source),'-map','0:v:0','-frames:v','4','-pix_fmt','yuv420p','-f','rawvideo','-'])
 # 120 x 68 macroblocks; crop 8 rows, square pixels, BT.709, progressive 25 fps
 sps=ue(2)+ue(1)+ue(0)*2+'00'+ue(0)+ue(2)+ue(1)+'0'+ue(119)+ue(67)+'111'+ue(0)*3+ue(4)
 sps+='1'+'1'+format(1,'08b')+'0'+'1'+'10101'+'00000001'*3+'0'+'1'+format(1,'032b')+format(50,'032b')+'1'+'0000'
 pps=ue(2)+ue(2)+'00'+ue(0)*3+'000'+ue(0)*3+'100'
 headers=nal(103,bytes([100,0,41])+pack(sps+'1'))+nal(104,pack(pps+'1'))
 stream=bytearray();frames=np.frombuffer(raw,np.uint8).reshape(4,-1)
 for idx,fr in enumerate(frames):
  stream.extend(headers);offset=0;planes=[]
  for z in (16,8,8):
   l=120*z*1080*z//16;plane=fr[offset:offset+l].reshape(-1,120*z);offset+=l
   planes.append(np.pad(plane,((0,z//2),(0,0)),mode='edge').reshape(68,z,120,z).transpose(0,2,1,3).reshape(68,120,z*z))
  mb=np.concatenate(planes,axis=2)
  for row in range(68):
   hdr=ue(row*120)+ue(7)+ue(2)+'0000'+ue(idx)+'00'+ue(0)+ue(1)
   body=pack(hdr+ue(25))+mb[row,0].tobytes()+b''.join(pack(ue(25))+b.tobytes() for b in mb[row,1:])+b'\x80'
   stream.extend(nal(101,body))
 sp.run(['ffmpeg','-n','-v','error','-xerror','-r','25','-f','h264','-i','pipe:0','-c','copy','-video_track_timescale','12800',str(dest)],input=stream,check=True)
 assert sp.check_output(['ffmpeg','-v','error','-xerror','-i',str(dest),'-f','rawvideo','-'])==raw
