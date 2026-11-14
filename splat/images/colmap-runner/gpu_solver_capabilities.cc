// Report build support without creating a CUDA context or requiring a GPU.
#include <ceres/internal/config.h>
#include <ceres/types.h>
#include <ceres/version.h>

#include <iostream>

#if defined(CERES_NO_CUDA) || defined(CERES_NO_CUDSS)
#error "The GPU solver image requires Ceres CUDA and cuDSS support."
#endif

int main() {
  const bool dense =
      ceres::IsDenseLinearAlgebraLibraryTypeAvailable(ceres::CUDA);
  const bool sparse =
      ceres::IsSparseLinearAlgebraLibraryTypeAvailable(ceres::CUDA_SPARSE);
  std::cout << "{\"ceres_version\":\"" << CERES_VERSION_STRING
            << "\",\"cuda_dense\":" << (dense ? "true" : "false")
            << ",\"cuda_sparse\":" << (sparse ? "true" : "false") << "}\n";
  return dense && sparse ? 0 : 2;
}
