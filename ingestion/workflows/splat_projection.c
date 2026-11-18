/* Independent COLMAP projection arithmetic; track and identity checks stay in Python. */
#include <math.h>
#include <stddef.h>
#include <stdint.h>

int splat_projection_abi(void) { return 1; }

int splat_project(size_t count, const double *xyz, const double *uv,
                  const double *rotation, const double *translation,
                  const double *camera, size_t parameters, double *errors,
                  double *squared_sum, uint64_t *negative_depth) {
    if (parameters != 4 && parameters != 5 && parameters != 8) return 3;
    double sum = *squared_sum;
    uint64_t depth = *negative_depth;
    for (size_t i = 0; i < count; ++i) {
        double x = xyz[3*i], y = xyz[3*i+1], z = xyz[3*i+2];
        double px = rotation[0]*x + rotation[1]*y + rotation[2]*z + translation[0];
        double py = rotation[3]*x + rotation[4]*y + rotation[5]*z + translation[1];
        double pz = rotation[6]*x + rotation[7]*y + rotation[8]*z + translation[2];
        if (pz <= 0) ++depth;
        if (fabs(pz) < 1e-12) return 1;
        double nx = px/pz, ny = py/pz;
        if (parameters != 4) {
            double radius = nx*nx + ny*ny;
            if (parameters == 5) {
                double factor = 1 + camera[4]*radius;
                nx *= factor;
                ny *= factor;
            } else {
                double k1 = camera[4], k2 = camera[5], p1 = camera[6], p2 = camera[7];
                double factor = 1 + k1*radius + k2*radius*radius;
                double distorted_x = nx*factor + 2*p1*nx*ny + p2*(radius + 2*nx*nx);
                double distorted_y = ny*factor + p1*(radius + 2*ny*ny) + 2*p2*nx*ny;
                nx = distorted_x;
                ny = distorted_y;
            }
        }
        double dx = camera[0]*nx + camera[2] - uv[2*i];
        double dy = camera[1]*ny + camera[3] - uv[2*i+1];
        double squared = dx*dx + dy*dy;
        if (!isfinite(squared)) return 2;
        sum += squared;
        errors[i] = sqrt(squared);
    }
    *squared_sum = sum;
    *negative_depth = depth;
    return 0;
}
