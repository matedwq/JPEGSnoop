#include "av1_tile_group.hpp"
#include <bit>
namespace cpv {
namespace {
unsigned axis_count(const std::vector<unsigned>& a,unsigned log){
    if(a.size()<2||a.size()>65||a.front()!=0||a.back()>16384||log>6)
        throw std::runtime_error("AV1 tile axis context");
    for(std::size_t i=1;i<a.size();++i)if(a[i]<=a[i-1])throw std::runtime_error("AV1 tile axis order");
    const auto n=static_cast<unsigned>(a.size()-1);
    if(n>(1u<<log)||log!=std::bit_width(n-1))throw std::runtime_error("AV1 tile log2 context");
    return n;
}
}
Av1TileGroup parse_av1_tile_group(std::span<const std::uint8_t> item,const Av1TileLayout& layout,std::size_t offset,std::size_t size,bool embedded){
    const unsigned cols=axis_count(layout.col_starts,layout.cols_log2),rows=axis_count(layout.row_starts,layout.rows_log2),count=cols*rows;
    if(item.size()>256u*1024u*1024u||offset>item.size()||!size||size>item.size()-offset||
       (count>1&&(layout.size_bytes<1||layout.size_bytes>4))||(count==1&&layout.size_bytes!=0))
        throw std::runtime_error("AV1 tile group context/bounds");
    const auto bytes=item.subspan(offset,size);
    std::size_t bit=0;
    auto read=[&](unsigned n){
        if(n>12||n>bytes.size()*8-bit)throw std::runtime_error("AV1 truncated tile group header");
        unsigned v=0;for(unsigned i=0;i<n;++i,++bit)v=(v<<1)|((bytes[bit/8]>>(7-bit%8))&1u);return v;
    };
    Av1TileGroup group;group.offset=offset;group.size=size;group.end=count-1;
    if(count>1)group.explicit_range=read(1);
    if(group.explicit_range){
        if(embedded)throw std::runtime_error("AV1 embedded tile group must cover frame");
        const unsigned n=layout.cols_log2+layout.rows_log2;
        group.start=read(n);group.end=read(n);
        if(group.start>group.end||group.end>=count)throw std::runtime_error("AV1 invalid tile group range");
    }
    while(bit%8)if(read(1))throw std::runtime_error("AV1 tile group nonzero alignment");
    group.header_bytes=bit/8;
    std::size_t pos=group.header_bytes;
    group.tiles.reserve(group.end-group.start+1);
    for(unsigned id=group.start;id<=group.end;++id){
        std::size_t length=size-pos;
        if(id!=group.end){
            if(layout.size_bytes>size-pos)throw std::runtime_error("AV1 truncated tile length");
            std::uint64_t minus_one=0;
            for(unsigned k=0;k<layout.size_bytes;++k)minus_one|=std::uint64_t(bytes[pos++])<<(8*k);
            const auto n=minus_one+1;
            if(n>size-pos)throw std::runtime_error("AV1 tile length exceeds group");
            length=static_cast<std::size_t>(n);
        }
        if(!length||length>size-pos)throw std::runtime_error("AV1 empty/outside tile");
        const unsigned row=id/cols,col=id%cols;
        group.tiles.push_back({id,row,col,layout.col_starts[col],layout.col_starts[col+1],
            layout.row_starts[row],layout.row_starts[row+1],offset+pos,length});
        pos+=length;
    }
    if(pos!=size)throw std::runtime_error("AV1 tile group incomplete byte coverage");
    return group;
}
std::vector<Av1TileGroup> collect_av1_tile_groups(std::span<const std::uint8_t> item,const Av1TileLayout& layout,std::size_t frame_header_bytes){
    const unsigned count=axis_count(layout.col_starts,layout.cols_log2)*axis_count(layout.row_starts,layout.rows_log2);
    const auto obus=parse_av1_obus(item);
    bool sequence=false,frame=false,embedded=false;unsigned next=0;
    std::vector<Av1TileGroup> groups;
    auto append=[&](Av1TileGroup g){
        if(g.start!=next)throw std::runtime_error("AV1 missing, duplicate or out-of-order tiles");
        next=g.end+1;groups.push_back(std::move(g));
    };
    for(const auto& o:obus){
        if(o.temporal_id||o.spatial_id)throw Av1FrameUnsupported("AV1 layered item deferred");
        switch(o.type){
        case 1:
            if(sequence||frame)throw std::runtime_error("AV1 sequence order");
            sequence=true;break;
        case 3:case 6:
            if(!sequence||frame||!frame_header_bytes||frame_header_bytes>o.payload_size)throw std::runtime_error("AV1 frame order/header size");
            frame=true;embedded=o.type==6;
            if(embedded)append(parse_av1_tile_group(item,layout,o.payload_offset+frame_header_bytes,o.payload_size-frame_header_bytes,true));
            else if(frame_header_bytes!=o.payload_size)throw std::runtime_error("AV1 standalone header size mismatch");
            break;
        case 4:
            if(!frame||embedded||next==count)throw std::runtime_error("AV1 unexpected tile group");
            append(parse_av1_tile_group(item,layout,o.payload_offset,o.payload_size,false));break;
        case 2:case 5:case 15:
            if(frame&&next!=count)throw Av1FrameUnsupported("AV1 interposed non-tile OBU deferred");
            break;
        default:throw Av1FrameUnsupported("AV1 unsupported OBU in still item");
        }
    }
    if(!sequence||!frame||next!=count)throw std::runtime_error("AV1 incomplete tile coverage");
    return groups;
}
}
