#!/usr/bin/env bash
set -euo pipefail

# Check whether COLMAP can detect and plausibly use GPU acceleration.
#
# This script is intended to run inside the COLMAP container image for quick diagnostics when a
# pod landed on a GPU node but feature extraction or matching still appears CPU-bound.

echo "=== COLMAP GPU Detection Test ==="
echo ""

# Check for CUDA runtime
echo "1. Checking for CUDA runtime..."
if command -v nvidia-smi &>/dev/null; then
	echo "[OK] nvidia-smi found"
	nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader
	echo ""
else
	echo "[FAIL] nvidia-smi not found (no GPU available or NVIDIA drivers not installed)"
	echo ""
fi

# Check CUDA libraries
echo "2. Checking for CUDA libraries..."
if [ -d "/usr/local/cuda" ] || [ -d "/usr/local/cuda-11.8" ]; then
	echo "[OK] CUDA installation found:"
	ls -la /usr/local/cuda*/lib64/libcudart.so* 2>/dev/null || echo "  (cudart library not found)"
	echo ""
else
	echo "[FAIL] CUDA installation not found"
	echo ""
fi

# Check COLMAP build info
echo "3. Checking COLMAP build configuration..."
if colmap --help 2>&1 | grep -i cuda >/dev/null; then
	echo "[OK] COLMAP mentions CUDA in help output"
else
	echo "[WARN] COLMAP help does not mention CUDA (may not be CUDA-enabled)"
fi

# Try to get COLMAP version and capabilities
colmap --version 2>&1 | head -5 || true
echo ""

# Check for GPU during a simple COLMAP operation
echo "4. Testing COLMAP GPU feature detection..."
echo "   (This will attempt to list available extractors)"
timeout 5 colmap feature_extractor --help 2>&1 | grep -A 5 "gpu" || echo "   No GPU-related options found in feature_extractor"
echo ""

echo "=== Test Complete ==="
echo ""
echo "Summary:"
echo "- If nvidia-smi worked and CUDA libraries are present, GPU acceleration should be available"
echo "- COLMAP from Ubuntu repos may not be CUDA-enabled by default"
echo "- For full GPU acceleration, consider building COLMAP from source with CUDA support"
echo ""
