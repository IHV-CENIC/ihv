FROM node:26.7.0-alpine3.24@sha256:aadf416b2cdce311a8811ba3f0608a61b77dbf997500e2eafe781b51f6a0b019 AS build

WORKDIR /splat-review
COPY splat/review/package.json splat/review/package-lock.json ./
RUN npm ci --ignore-scripts \
    && mkdir -p /viewer/node_modules/three /viewer/node_modules/@sparkjsdev/spark/dist \
    && (cd node_modules/three && cp -a --parents LICENSE build/three.module.js build/three.core.js \
        examples/jsm/controls/OrbitControls.js examples/jsm/loaders/PLYLoader.js \
        examples/jsm/postprocessing/Pass.js /viewer/node_modules/three/) \
    && cp node_modules/@sparkjsdev/spark/dist/spark.module.js /viewer/node_modules/@sparkjsdev/spark/dist/ \
    && cp node_modules/@sparkjsdev/spark/LICENSE /viewer/node_modules/@sparkjsdev/spark/
COPY splat/review/index.html splat/review/review-catalog.css splat/review/review-catalog.js \
     splat/review/review-details.js splat/review/review-controls.js splat/review/camera-path-overlay.js \
     splat/review/seed-reference-overlay.js splat/review/public/direction-trials.js \
     splat/review/public/bnorth-0713-sky-v1.jpg /viewer/

FROM nginxinc/nginx-unprivileged:1.30.4-alpine3.24@sha256:44e36330f74d4f3a1d4e222acca9e23b401fb87811a7597024502bb759c4dd49

COPY --chown=101:101 --from=build /viewer/ /usr/share/nginx/html/splats/
COPY --chown=101:101 splat/review/nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 8080
