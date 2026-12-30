#include "hevc_reconstruct.hpp"
#include "decode_policy.hpp"
#include "plane_range.hpp"
#include "hevc_picture_deblock.hpp"
#include "hevc_substreams.hpp"
#include "hevc_intra_prediction.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
constexpr std::uint16_t unavailable=65535;
constexpr std::uint64_t max_plane_samples=256ULL*1024*1024;
int sample_at(const HevcSamplePlane& p,int x,int y){
    if(x<0||y<0||unsigned(x)>=p.width||unsigned(y)>=p.height)return -1;
    auto v=p.samples[std::size_t(y)*p.width+unsigned(x)];
    return v==unavailable?-1:int(v);
}
}
std::vector<int> hevc_add_residual(std::span<const int> pred,std::span<const int> residual,unsigned depth){
    if((depth!=8&&depth!=10&&depth!=12)||pred.empty()||pred.size()>1024||
       (!residual.empty()&&residual.size()!=pred.size()))
        throw std::runtime_error("HEVC reconstruction block input");
    const int maximum=(1<<depth)-1;
    std::vector<int> out;out.reserve(pred.size());
    for(std::size_t i=0;i<pred.size();++i){
        int d=residual.empty()?0:residual[i];
        if(pred[i]<0||pred[i]>maximum||d< -32768||d>32767)
            throw std::runtime_error("HEVC reconstruction sample range");
        out.push_back(std::clamp(pred[i]+d,0,maximum));
    }
    return out;
}
HevcReconstruction reconstruct_hevc_picture(const HevcPicture& p,const HevcReconstructedConsumer& consume,HevcDeblockMap* deblock,const HevcCtuConsumer& consume_ctu){
    if(!hevc_intra_supported(p))
        throw std::runtime_error("HEVC reconstruction scope");
    const auto& x=p.sps.core.prefix;const auto& h=p.slices.front().header;
    if(!x.width||!x.height||x.width>30000||x.height>30000||
       x.chroma>3||(x.luma_depth!=8&&x.luma_depth!=10&&x.luma_depth!=12)||
       (x.chroma&&(x.chroma_depth!=x.luma_depth||x.width%2||x.height%2)))
        throw std::runtime_error("HEVC reconstruction geometry");
    std::uint64_t count=std::uint64_t(x.width)*x.height;
    if(x.chroma)count+=x.chroma==3?2*count:x.chroma==2?count:count/2;
    if(count>max_plane_samples)throw std::runtime_error("HEVC reconstruction resource limit");
    HevcReconstruction out;out.bit_depth=x.luma_depth;out.chroma=x.chroma;
    for(unsigned c=0;c<(x.chroma?3u:1u);++c){
        auto& plane=out.planes[c];unsigned scale=c&&x.chroma!=3?2:1;
        plane.width=x.width/scale;plane.height=x.height/(c&&x.chroma==1?2:1);
        plane.samples.assign(std::size_t(plane.width)*plane.height,unavailable);
    }
    if(deblock)*deblock=HevcDeblockMap(x.width,x.height,x.luma_depth);
    const auto weights=hevc_intra_weights(p);
    HevcQpState qp({h.qp,p.pps.cb_offset+h.cb_delta,p.pps.cr_offset+h.cr_delta,x.luma_depth,
                       x.ctb_log2,x.min_cb_log2,p.pps.qp_delta_depth,p.pps.cu_qp_delta,p.pps.wpp,
                       p.sps.core.scaling_enabled?&weights:nullptr,x.chroma==3,x.chroma>=2});
    std::vector<HevcDequantBlock> dequant;
    out.syntax=inspect_hevc_integrated_slice(p,[&](unsigned ox,unsigned oy,const HevcIntegratedCtu& ctu){
        if(deblock&&ctu.prefix.closed)deblock->restrict_ctu(ox,oy,1u<<x.ctb_log2,ctu.prefix.closed);
        if(consume_ctu)consume_ctu(ox,oy,ctu);
        // Reuse the qualified QP engine once per CTU, then consume its output
        // in exactly the TU/component order used by reconstruction.
        dequant.clear();
        dequant.reserve(ctu.coded_blocks);
        qp.consume(ox,oy,ctu,[&](HevcDequantBlock&& z){dequant.push_back(std::move(z));},
            [&](unsigned px,unsigned py,unsigned log,int q){if(deblock)deblock->set_cu_qp(px,py,log,q);},!consume&&!decode_policy.scalar);
        if(deblock&&p.pps.transquant_bypass)for(const auto& cu:ctu.cus)if(cu.syntax.bypass)
            deblock->mark_lossless(ox+cu.syntax.x,oy+cu.syntax.y,cu.syntax.log2_size);
        std::size_t cursor=0;
        for(const auto& cu:ctu.cus)for(const auto& tu:cu.tus){
            if(deblock&&tu.syntax.log2_size)deblock->mark_tu(ox+tu.syntax.x,oy+tu.syntax.y,tu.syntax.log2_size);
            for(unsigned c=0;c<(x.chroma?3u:1u);++c){
                const auto& t=tu.syntax;
                unsigned log=c?t.chroma_log2:t.log2_size;
                if(!log)continue; // Chroma for four 4x4 luma TUs belongs to last TU.
                if(log<2||log>5)throw std::runtime_error("HEVC reconstruction transform size");
                unsigned n=1u<<log,scale=c&&x.chroma!=3?2:1;
                unsigned sy=c&&x.chroma==1?2:1;
                unsigned px=ox/scale+(c?t.chroma_x:t.x),py=oy/sy+(c?t.chroma_y:t.y);
                auto& plane=out.planes[c];
                if(px+n>plane.width||py+n>plane.height)throw std::runtime_error("HEVC reconstruction block bounds");
                unsigned mode=c?tu.chroma_mode:tu.luma_mode;
                bool coded=tu.residual[c].has_value();
                bool constant=false;
                int offset=0;
                std::vector<int> residual;
                if(coded){
                    if(cursor>=dequant.size())throw std::runtime_error("HEVC missing dequant block");
                    const auto& z=dequant[cursor++];
                    if(z.component!=c||z.x!=px*scale||z.y!=py*sy||z.log2_size!=log)
                        throw std::runtime_error("HEVC dequant reconstruction order");
                    if(cu.syntax.bypass)residual=z.coefficients;
                    else if(tu.skip[c]){
                        // H.265 inverse transform skip, default dynamic range 15.
                        const int shift=15-int(x.luma_depth+log);
                        residual.reserve(z.coefficients.size());
                        for(int value:z.coefficients)
                            residual.push_back(shift>0?(value+(1<<(shift-1)))>>shift:value);
                    }else if(z.dc){
                        // A constant inverse DCT needs no residual raster. The
                        // horizontal and vertical integer rounding stay separate.
                        const auto shift=20-x.luma_depth;
                        offset=(((*z.dc+1)>>1)*64+(1<<(shift-1)))>>shift;
                        constant=true;
                    }else residual=hevc_inverse_transform(z.coefficients,log,x.luma_depth,c==0&&log==2);
                    ++out.coded_blocks;
                }
                // With both edges available, DC uses only the first n
                // references on either side. No ring substitution, reference
                // smoothing or intermediate prediction raster is required.
                if(mode==1&&!consume&&!decode_policy.scalar&&(!coded||constant)&&
                   px&&py&&!ctu.unavailable){
                    const auto stride=plane.width;
                    auto* start=plane.samples.data()+std::size_t(py)*stride+px;
                    auto* above=start-stride;
                    auto* side=start-1;
                    unsigned sum=n;
                    bool complete=true;
                    for(unsigned i=0;i<n;++i){
                        complete&=above[i]!=unavailable&&side[i*stride]!=unavailable;
                        sum+=above[i]+side[i*stride];
                    }
                    if(complete){
                        const int dc=int(sum>>(log+1));
                        auto clip=[&](int v){
                            return static_cast<std::uint16_t>(std::clamp(v+offset,0,(1<<x.luma_depth)-1));
                        };
                        for(unsigned j=0;j<n;++j){
                            auto* line=start+j*stride;
                            std::uint16_t mask=unavailable;
                            for(unsigned i=0;i<n;++i)mask&=line[i];
                            if(mask!=unavailable)
                                throw std::runtime_error("HEVC reconstructed sample overlap");
                            std::fill_n(line,n,clip(dc));
                        }
                        if(!c&&n<32){
                            start[0]=clip((side[0]+above[0]+2*dc+2)/4);
                            for(unsigned i=1;i<n;++i){
                                start[i]=clip((above[i]+3*dc+2)/4);
                                start[i*stride]=clip((side[i*stride]+3*dc+2)/4);
                            }
                        }
                        ++out.blocks;out.samples+=n*n;
                        continue;
                    }
                }
                std::array<int,64> topStorage,leftStorage;
                auto top=std::span(topStorage).first(2*n),left=std::span(leftStorage).first(2*n);
                auto reference=[&](int i,int j){
                    if(ctu.unavailable){
                        const int dx=(i*int(scale)-int(ox))>>x.ctb_log2;
                        const int dy=(j*int(sy)-int(oy))>>x.ctb_log2;
                        if(ctu.unavailable&(1u<<(4+dy*3+dx)))return -1;
                    }
                    return sample_at(plane,i,j);
                };
                for(unsigned i=0;i<2*n;++i){
                    top[i]=reference(int(px+i),int(py)-1);
                    left[i]=reference(int(px)-1,int(py+i));
                }
                int corner=reference(int(px)-1,int(py)-1);
                auto refs=hevc_prepare_intra_references(log,x.luma_depth,x.chroma==3?0:c,mode,
                    !c&&p.sps.core.strong_smoothing,bool(p.sps.range_flags&8u),corner,top,left);
                auto prediction=hevc_intra_predict(log,x.luma_depth,c,mode,refs.corner,refs.top,refs.left);
                // Preserve the prediction only for an explicit trace consumer.
                auto pixels=consume?hevc_add_residual(prediction,residual,x.luma_depth):std::move(prediction);
                if(constant){
                    for(auto& pixel:pixels)pixel=std::clamp(pixel+offset,0,(1<<x.luma_depth)-1);
                }else if(coded&&!consume){
                    if(residual.size()!=pixels.size())throw std::runtime_error("HEVC residual size");
                    for(std::size_t i=0;i<pixels.size();++i)
                        pixels[i]=std::clamp(pixels[i]+residual[i],0,(1<<x.luma_depth)-1);
                }
                for(unsigned j=0;j<n;++j)for(unsigned i=0;i<n;++i){
                    auto& dst=plane.samples[std::size_t(py+j)*plane.width+px+i];
                    if(dst!=unavailable)throw std::runtime_error("HEVC reconstructed sample overlap");
                    dst=static_cast<std::uint16_t>(pixels[j*n+i]);
                }
                ++out.blocks;out.samples+=pixels.size();
                if(consume)consume({c,px*scale,py*sy,log,mode,coded,std::move(refs),
                    std::move(prediction),std::move(pixels)});
            }
        }
        if(cursor!=dequant.size())throw std::runtime_error("HEVC unused dequant block");
    });
    if(out.samples!=count||out.coded_blocks!=out.syntax.coded_blocks)
        throw std::runtime_error("HEVC reconstruction coverage");
    for(const auto& plane:out.planes)
        if(plane_exceeds(plane.samples,unavailable-1))
            throw std::runtime_error("HEVC incomplete sample plane");
    return out;
}
} // namespace cpv
