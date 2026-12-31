/* Heretic 3D CPU renderer: opaque z-buffered triangles and extrusion strokes.
 * No GL or Python ABI dependency.  The caller owns all buffers. */
#include <stdint.h>
#include <math.h>
#include <stddef.h>

static int lower(float v,int max) { return v<=0?0:v>=max?max:(int)floorf(v); }
static int upper(float v,int max) { return v<=0?0:v>=max?max:(int)ceilf(v); }
static float fmin3(float a,float b,float c) { return fminf(a,fminf(b,c)); }
static float fmax3(float a,float b,float c) { return fmaxf(a,fmaxf(b,c)); }

void triangles(int w,int h,int n,const float *v,const uint32_t *colors,const int32_t *ids,
               uint32_t *image,float *depth,int32_t *pick) {
    for(int i=0;i<n;++i,v+=9) {
        float ax=v[0],ay=v[1],az=v[2],bx=v[3],by=v[4],bz=v[5],cx=v[6],cy=v[7],cz=v[8];
        float den=(by-cy)*(ax-cx)+(cx-bx)*(ay-cy);
        if(!isfinite(den)||fabsf(den)<1e-10f) continue;
        int x0=lower(fmin3(ax,bx,cx),w),x1=upper(fmax3(ax,bx,cx),w);
        int y0=lower(fmin3(ay,by,cy),h),y1=upper(fmax3(ay,by,cy),h);
        float ux=(by-cy)/den,uy=(cx-bx)/den,vx=(cy-ay)/den,vy=(ax-cx)/den;
        for(int y=y0;y<y1;++y) {
            float a=ux*(x0+.5f-cx)+uy*(y+.5f-cy);
            float b=vx*(x0+.5f-cx)+vy*(y+.5f-cy);
            size_t j=(size_t)y*w+x0;
            for(int x=x0;x<x1;++x,++j,a+=ux,b+=vx) {
                float c=1-a-b;
                if(a<-.00001f||b<-.00001f||c<-.00001f) continue;
                float z=a*az+b*bz+c*cz;
                if(z<depth[j]) { depth[j]=z;image[j]=colors[i];pick[j]=ids[i]; }
            }
        }
    }
}

/* Cylindrical approximation, with visible rounded tops and correct occlusion.
 * radius in pixels, depth in mm; view scale converts between them. */
void strokes(int w,int h,int n,const float *v,const uint32_t *colors,const float *radius,
             float scale,uint32_t *image,float *depth) {
    for(int i=0;i<n;++i,v+=6) {
        float ax=v[0],ay=v[1],az=v[2],bx=v[3],by=v[4],bz=v[5],r=radius[i];
        if(!isfinite(ax+ay+az+bx+by+bz+r)||r<=0) continue;
        float dx=bx-ax,dy=by-ay,d2=dx*dx+dy*dy,r2=r*r;
        int x0=lower(fminf(ax,bx)-r,w),x1=upper(fmaxf(ax,bx)+r,w);
        int y0=lower(fminf(ay,by)-r,h),y1=upper(fmaxf(ay,by)+r,h);
        uint32_t color=colors[i];
        for(int y=y0;y<y1;++y) {
            size_t j=(size_t)y*w+x0;
            for(int x=x0;x<x1;++x,++j) {
                float t=d2>1e-12f?((x+.5f-ax)*dx+(y+.5f-ay)*dy)/d2:0;
                t=fminf(1,fmaxf(0,t));
                float a=x+.5f-ax-t*dx,b=y+.5f-ay-t*dy,d=a*a+b*b;
                if(d>r2)continue;
                float normal=sqrtf(fmaxf(0,1-d/r2));
                float z=az+t*(bz-az)-normal*r/scale;
                if(z>=depth[j])continue;
                float light=.64f+.36f*normal;
                uint32_t rr=(uint32_t)(((color>>16)&255)*light),gg=(uint32_t)(((color>>8)&255)*light),bb=(uint32_t)((color&255)*light);
                depth[j]=z;image[j]=0xff000000u|(rr<<16)|(gg<<8)|bb;
            }
        }
    }
}

/* Sample vertical rays at cell centers. Store all surface crossings up to a
 * bounded limit; overfull or inconsistent rays are deliberately not estimated.
 * Flags: +1 upward, -1 downward steep, -2 downward overhang. */
void support_hits(int n,const float *v,int grid,float step,int limit,float threshold,
                  float *heights,int8_t *flags,uint8_t *counts,const uint8_t *blocked) {
    for(int i=0;i<n;++i,v+=9) {
        float ax=v[0],ay=v[1],az=v[2],bx=v[3],by=v[4],bz=v[5],cx=v[6],cy=v[7],cz=v[8];
        float nx=(by-ay)*(cz-az)-(bz-az)*(cy-ay);
        float ny=(bz-az)*(cx-ax)-(bx-ax)*(cz-az);
        float nz=(bx-ax)*(cy-ay)-(by-ay)*(cx-ax);
        float len=sqrtf(nx*nx+ny*ny+nz*nz);
        if(!isfinite(len)||fabsf(nz)<1e-9f) continue;
        int8_t type=nz>0?1:(!blocked[i]&&-nz/len>=threshold?-2:-1);
        int x0=lower(fmin3(ax,bx,cx)/step,grid),x1=upper(fmax3(ax,bx,cx)/step,grid);
        int y0=lower(fmin3(ay,by,cy)/step,grid),y1=upper(fmax3(ay,by,cy)/step,grid);
        float den=(by-cy)*(ax-cx)+(cx-bx)*(ay-cy);
        for(int y=y0;y<y1;++y) for(int x=x0;x<x1;++x) {
            float px=(x+.5f)*step,py=(y+.5f)*step;
            float a=((by-cy)*(px-cx)+(cx-bx)*(py-cy))/den;
            float b=((cy-ay)*(px-cx)+(ax-cx)*(py-cy))/den,c=1-a-b;
            if(a<-.00001f||b<-.00001f||c<-.00001f)continue;
            float z=a*az+b*bz+c*cz;
            if(!isfinite(z)||z<-.001f||z>150.001f)continue;
            int k=y*grid+x,count=counts[k];if(count>limit)continue;
            size_t j=(size_t)k*limit;
            int found=0;
            for(int p=0;p<count;++p)if(fabsf(heights[j+p]-z)<.0001f&&flags[j+p]==type){found=1;break;}
            if(found)continue;
            if(count==limit){counts[k]=limit+1;continue;}
            heights[j+count]=z;flags[j+count]=type;counts[k]=count+1;
        }
    }
}
