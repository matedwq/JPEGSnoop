#pragma once
#include "build_architecture.hpp"
#ifdef CPV_ARM64
#include "arch/arm64/thumbnail_sums.hpp"
#else
#include "arch/amd64/thumbnail_sums.hpp"
#endif
