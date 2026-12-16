#include "webp_vp8.hpp"
#include <stdexcept>
#include <iostream>
void require(bool b,const char* s){if(!b)throw std::runtime_error(s);}
int main(){try{
    cpv::Vp8Header h;
    auto q=cpv::vp8_quant_matrix(h,0);
    require(q.y_dc==4&&q.y_ac==4&&q.y2_dc==8&&q.y2_ac==8&&q.uv_dc==4&&q.uv_ac==4,"minimum");
    h.quantizer=127;q=cpv::vp8_quant_matrix(h,0);
    require(q.y_dc==157&&q.y_ac==284&&q.y2_dc==314&&q.y2_ac==440&&q.uv_dc==132&&q.uv_ac==284,"maximum");
    h.segmented=true;h.absolute=true;h.segment_quant[2]=-127;h.quant_delta.fill(15);
    q=cpv::vp8_quant_matrix(h,2);require(q.y_dc==4&&q.y2_ac==8&&q.uv_dc==4,"negative clamp");
    h.absolute=false;h.segment_quant[2]=127;q=cpv::vp8_quant_matrix(h,2);
    require(q.y_dc==157&&q.y2_ac==440&&q.uv_dc==132,"positive clamp");
    cpv::Vp8Coefficients b{};b[0]=-2114;b[15]=2114;
    auto v=cpv::vp8_dequantize(b,314,440);
    require(v[0]==-663796&&v[15]==930160,"wide dequant");
    std::cout<<"Native VP8 dequantization: endpoint/clamp/wide arithmetic PASS\n";return 0;
}catch(const std::exception& ex){std::cerr<<ex.what()<<'\n';return 1;}}
