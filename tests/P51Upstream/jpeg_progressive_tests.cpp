#include "jpeg.hpp"
#include <iostream>
#include <stdexcept>
#include <string_view>
#include <vector>
#include <array>
#include <algorithm>
#include <filesystem>
#include <fstream>
using Bytes=std::vector<std::uint8_t>;
Bytes decode64(std::string_view s){
    constexpr std::string_view alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    Bytes out;unsigned v=0,n=0;
    for(char c:s){if(c=='=')break;auto pos=alphabet.find(c);if(pos==alphabet.npos)throw std::runtime_error("fixture base64");v=(v<<6)|static_cast<unsigned>(pos);n+=6;if(n>=8){n-=8;out.push_back(static_cast<std::uint8_t>(v>>n));}}
    return out;
}
void require(bool ok,const char* message){if(!ok)throw std::runtime_error(message);}
void reject(const Bytes& b){try{(void)cpv::decode_jpeg(b);}catch(const std::runtime_error&){return;}throw std::runtime_error("invalid progressive JPEG accepted");}
struct Pair{unsigned w,h;std::string_view baseline,progressive;};
// Generated independently with Pillow 12.3.0 / libjpeg, see generator.
// The last pair uses restart interval 1 and 4:2:2 chroma.
constexpr Pair pairs[]={
{9,9,
"/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAcFBQYFBAcGBgYIBwcICxILCwoKCxYPEA0SGhYbGhkWGRgcICgiHB4mHhgZIzAkJiorLS4tGyIyNTEsNSgsLSz/wAALCAAJAAkBAREA/8QAFgABAQEAAAAAAAAAAAAAAAAABQQI/8QAJRAAAgEDAAsBAAAAAAAAAAAAAQIDAAQFBhESExQhNVV0k7PS/9oACAEBAAA/AIVxMePeBY7iyyMiXIWNZpeNKoFigEawkKFGtkUuVQqE5bRKqG95ie0r7br8UpoT1aTzb75W9Znr/9k=",
"/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAcFBQYFBAcGBgYIBwcICxILCwoKCxYPEA0SGhYbGhkWGRgcICgiHB4mHhgZIzAkJiorLS4tGyIyNTEsNSgsLSz/wgALCAAJAAkBAREA/8QAFgABAQEAAAAAAAAAAAAAAAAABAMH/9oACAEBAAAAAYNVmf8A/8QAGhAAAgIDAAAAAAAAAAAAAAAAAAMBBBETM//aAAgBAQABBQLVCzKil1P/xAAgEAABAwIHAAAAAAAAAAAAAAABAAIRAxIQITNRcqGx/9oACAEBAAY/AhDmVDdlJv2EQtLtyPN/jcP/xAAcEAACAQUBAAAAAAAAAAAAAAABESEAEDFBYfD/2gAIAQEAAT8hBggCBECSisgNBLcCuPzy+T//2gAIAQEAAAAQf//EABcQAQEBAQAAAAAAAAAAAAAAAAERECH/2gAIAQEAAT8QAxuhiNABVNRzSGhRX//Z"},
{17,9,
"/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAcFBQYFBAcGBgYIBwcICxILCwoKCxYPEA0SGhYbGhkWGRgcICgiHB4mHhgZIzAkJiorLS4tGyIyNTEsNSgsLSz/2wBDAQcICAsJCxULCxUsHRkdLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCz/wAARCAAJABEDASIAAhEBAxEB/8QAGQAAAgMBAAAAAAAAAAAAAAAAAAYCBAUH/8QAKBAAAgECBAQHAQAAAAAAAAAAAQIDAAQFBhESNkJ1sxQVISIjUpPS/8QAFgEBAQEAAAAAAAAAAAAAAAAABAEF/8QAJREAAQMBBwUBAAAAAAAAAAAAAQIRIQAEEzFRYZLSIkFSU4HB/9oADAMBAAIRAxEAPwCy9tbYPJayT3Eq2hmaRZ7c7SrIWYb20UJrqE0PKW9509YwTeDuRiUyR2omjHxNPFuUEMC4caBUB3Ou7mVQNraUr4LxFe9absS06YfxZl/p8PYjo1rtNwooUHaHBbIxi3zXM1UoUq9QTKQzsJ6SfyO+uL4XmmUPvmb8p/6orpVFIn2L3DjWS1l8Fbhwr//Z",
"/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAcFBQYFBAcGBgYIBwcICxILCwoKCxYPEA0SGhYbGhkWGRgcICgiHB4mHhgZIzAkJiorLS4tGyIyNTEsNSgsLSz/2wBDAQcICAsJCxULCxUsHRkdLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCz/wgARCAAJABEDASIAAhEBAxEB/8QAGQAAAgMBAAAAAAAAAAAAAAAAAAUBAwQG/8QAFgEBAQEAAAAAAAAAAAAAAAAAAwAE/9oADAMBAAIQAxAAAAGyFborCdKJk//EABsQAAEFAQEAAAAAAAAAAAAAAAEAAgMSNAQT/9oACAEBAAEFAqthINHevIodEetf/8QAGxEAAgEFAAAAAAAAAAAAAAAAAAFREiOR0eH/2gAIAQMBAT8BSbqUaLUPPD//xAAbEQACAQUAAAAAAAAAAAAAAAAAAQMREoKR4f/aAAgBAgEBPwGWSx0Zk98P/8QAIRAAAQMBCQAAAAAAAAAAAAAAAQACEXMEEBITMUSRscH/2gAIAQEABj8CaS44ZmWrMMNkaSFueCn1vCrPTHQu/8QAHxAAAgEEAgMAAAAAAAAAAAAAAREhADFBYRBRcaHw/9oACAEBAAE/ISAo8IkQzJhdeHNRnljheXgXIeQLGtv13XveYN//2gAMAwEAAgADAAAAEPw//8QAHBEAAwABBQAAAAAAAAAAAAAAAREhADFBYcHh/9oACAEDAQE/EGmaCaFo9TfnVrxM/wD/xAAcEQACAgIDAAAAAAAAAAAAAAABEQAhMVFhgeH/2gAIAQIBAT8QfCapgrRrK652Zfij/8QAGhABAQEAAwEAAAAAAAAAAAAAAREhIDFBYf/aAAgBAQABPxB4VQqSGQukvrWbJCB1YgSYC/EBhxbEwX//2Q=="},
{9,9,
"/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAcFBQYFBAcGBgYIBwcICxILCwoKCxYPEA0SGhYbGhkWGRgcICgiHB4mHhgZIzAkJiorLS4tGyIyNTEsNSgsLSz/2wBDAQcICAsJCxULCxUsHRkdLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCz/wAARCAAJAAkDAREAAhEBAxEB/8QAFwAAAwEAAAAAAAAAAAAAAAAAAwQFB//EACYQAAIBAgILAQAAAAAAAAAAAAECBAADESITFBYhMTNBUnSSstH/xAAYAQADAQEAAAAAAAAAAAAAAAAEBQYCA//EAC0RAAIAAwUDDQAAAAAAAAAAAAECAAQRAwUSISIVMdI0NUFCUVNUcXKRorGy/9oADAMBAAIRAxEAPwBq2zRbMCdeeO2uNaXQxUFxgmIBuEHOCRirAZenE7hJezVVewwYANNWLJnmW6O2hWoLAYqFRSNTcsliyy8sWGEk56QHKNQkHcKAGmgEBurVon7GR++T6H9ojaU53Vt7vxQ52tOeAHw4oGvNjebG+LdUVzcml/S/3EZePNw85j8mNVrpDeP/2Q==",
"/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAcFBQYFBAcGBgYIBwcICxILCwoKCxYPEA0SGhYbGhkWGRgcICgiHB4mHhgZIzAkJiorLS4tGyIyNTEsNSgsLSz/2wBDAQcICAsJCxULCxUsHRkdLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCz/wgARCAAJAAkDAREAAhEBAxEB/8QAFwAAAwEAAAAAAAAAAAAAAAAAAgMEBv/EABgBAAMBAQAAAAAAAAAAAAAAAAMEBQEC/9oADAMBAAIQAxAAAAFodnI4NGNqum//xAAZEAACAwEAAAAAAAAAAAAAAAAAAQIUIkH/2gAIAQEAAQUCWVTidP/EACQRAAADBQkAAAAAAAAAAAAAAAEDIQACEUGxBBAUNFOBk9Hw/9oACAEDAQE/ATSwcECy4pssB9KclbFnaFO2tGX5KXf/xAAkEQABAAcJAAAAAAAAAAAAAAABAAIDETFBcQQQFCEzUqHR4f/aAAgBAgEBPwFmqACo50s3ivk4wTEttq/PaWPTZ0N3/8QAHxAAAQIGAwAAAAAAAAAAAAAAAgAhARAREiJCcoHB/9oACAEBAAY/AgONudGF+1sh5j5L/8QAHRAAAgEEAwAAAAAAAAAAAAAAAREAEEFRYZGh8P/aAAgBAQABPyEifkwLZdtG03cIPBij/9oADAMBAAIAAwAAABBNf//EAB0RAQABAwUAAAAAAAAAAAAAAAERACExEFFhcbH/2gAIAQMBAT8QeESW9g4lHBAMWoblODVj79NP/8QAHREBAAEDBQAAAAAAAAAAAAAAASEAEVEQMUHw8f/aAAgBAgEBPxCAeblLLwzZuEEEWr0qu5zp/8QAGxABAAICAwAAAAAAAAAAAAAAAREhEDFh0fH/2gAIAQEAAT8QoEhEJgoaqSBw217fvL7/2Q=="},
{19,17,
"/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAcFBQYFBAcGBgYIBwcICxILCwoKCxYPEA0SGhYbGhkWGRgcICgiHB4mHhgZIzAkJiorLS4tGyIyNTEsNSgsLSz/2wBDAQcICAsJCxULCxUsHRkdLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCz/wAARCAARABMDASEAAhEBAxEB/8QAGAAAAwEBAAAAAAAAAAAAAAAAAAMEBgX/xAAaEAACAwEBAAAAAAAAAAAAAAAAAwEEYTEh/8QAGAEBAAMBAAAAAAAAAAAAAAAABQMEBgL/xAAaEQACAwEBAAAAAAAAAAAAAAAAAwEEMSFB/90ABAAB/9oADAMBAAIRAxEAPwDDLpYVrpYbC20jpOw//9DMxS84ArLRyHcP/9HjLpYVrpYPW2glJ2H/0kxS84B3LSWHcP/TQsrWKWzLUvD/1LI4BXkrxh//2Q==",
"/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAcFBQYFBAcGBgYIBwcICxILCwoKCxYPEA0SGhYbGhkWGRgcICgiHB4mHhgZIzAkJiorLS4tGyIyNTEsNSgsLSz/2wBDAQcICAsJCxULCxUsHRkdLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCz/wgARCAARABMDASEAAhEBAxEB/8QAGAABAQEBAQAAAAAAAAAAAAAAAwAFAgT/xAAYAQEAAwEAAAAAAAAAAAAAAAAEAgMFAf/dAAQAAf/aAAwDAQACEAMQAAABwm2I/wD/0MyU7//R8TPD/9Li7L//0zZWV//Uarr/AP/EABcQAQEBAQAAAAAAAAAAAAAAAAABAhL/2gAIAQEAAQUCmH//0Jh//9Hh/9KYf//TmH//1OH/1Y//1o//13//xAAXEQEBAQEAAAAAAAAAAAAAAAAAAwIS/9oACAEDAQE/AY7f/9Dt/9GO3//S7f/Ti//Uf//EABcRAQEBAQAAAAAAAAAAAAAAAAADAhL/2gAIAQIBAT8Brp//0On/0a6f/9Lp/9Or/9R//8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQAGPwJ//9B//9F//9J//9N//9R//9V//9Z//9d//8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPyEf/9Af/9E//9If/9Mf/9Q//9U//9Y//9d//9oADAMBAAIAAwAAABCP/9Av/9Gf/9I//9Of/9QP/8QAGBEBAAMBAAAAAAAAAAAAAAAAAAEhMUH/2gAIAQMBAT8Qyf/Qij//0cn/0oo//9Pl/9SMf//EABURAQEAAAAAAAAAAAAAAAAAAAAB/9oACAECAQE/EH//0K//0X//0q//03//1K//xAAYEAEAAwEAAAAAAAAAAAAAAAAAATFhIf/aAAgBAQABPxDF/9DF/9GOaf/Sxf/Txf/Ujmn/1T//1j//14p//9k="}
};
constexpr std::array<std::size_t,8> fixtureSizes{233,363,465,715,463,727,376,764};
constexpr std::array<std::uint32_t,8> fixtureHashes{0x51a2afa0u,0xba67312bu,0x299b452au,0x5cf2320cu,0xf7d67aecu,0xf29861abu,0xfd10923u,0xe7e9eeefu};
void verifyFixture(const Bytes& b,unsigned i){
    std::uint32_t hash=2166136261u;for(auto v:b)hash=(hash^v)*16777619u;
    require(b.size()==fixtureSizes[i]&&hash==fixtureHashes[i],"fixture transport integrity");
}
int main(int argc,char** argv){try{
    if(argc>2)throw std::runtime_error("usage: jpeg_progressive_tests [fixture-export-directory]");
    if(argc==2)std::filesystem::create_directories(argv[1]);
    unsigned passed=0,rejected=0;
    for(auto& p:pairs){
        std::cout<<"Progressive pair "<<passed<<" "<<p.w<<"x"<<p.h<<std::endl;
        auto bytes=decode64(p.progressive),baseline=decode64(p.baseline);
        verifyFixture(baseline,passed*2);verifyFixture(bytes,passed*2+1);
        auto expected=cpv::decode_jpeg(baseline);
        std::cout<<"  baseline PASS; progressive decode"<<std::endl;
        auto actual=cpv::decode_jpeg(bytes);
        require(actual.width==p.w&&actual.height==p.h&&expected.width==p.w&&expected.height==p.h,"progressive dimensions");
        require(actual.pixels==expected.pixels,"progressive vs baseline coefficient/pixel parity");
        if(argc==2){
            for(bool prog:{false,true}){
                auto path=std::filesystem::path(argv[1])/(std::to_string(passed)+(prog?"-progressive.jpg":"-baseline.jpg"));
                auto& data=prog?bytes:baseline;
                std::ofstream out(path,std::ios::binary|std::ios::trunc);
                out.write(reinterpret_cast<const char*>(data.data()),static_cast<std::streamsize>(data.size()));
                if(!out)throw std::runtime_error("fixture export");
            }
        }
        ++passed;
        for(std::size_t n=0;n<bytes.size();++n){reject(Bytes(bytes.begin(),bytes.begin()+n));++rejected;}
        auto bad=bytes;
        for(std::size_t i=0;i+10<bad.size();++i)if(bad[i]==255&&bad[i+1]==218){
            unsigned length=unsigned(bad[i+2])*256+bad[i+3];
            bad[i+length+1]=0x34; // invalid Ah/Al progression
            reject(bad);++rejected;break;
        }
    }
    std::cout<<"Native progressive JPEG: "<<passed<<"/4 independent libjpeg pairs BGRA exact; "<<rejected<<" malformed/truncated rejected; architecture "<<cpv::build_architecture<<"\n";
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
