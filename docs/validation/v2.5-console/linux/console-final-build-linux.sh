#!/bin/sh
set -eu
b=/var/tmp/cpmwb-v241-qualification
cd "$b"
cmake -S source/prototype -B build-arm64 -DCMAKE_PREFIX_PATH=/home/nathanael/cpmimage-review/cpmimage-feasibility/packaging/qt-linux/install -DCMAKE_BUILD_TYPE=Release -DCPMWB_VERSION=2.5.0 -DCPMWB_BUILD_CHANNEL=Preview -DCPMWB_BUILD_COMMIT=05bfe1ad21c78c879d276c19955b477838808ad9
cmake --build build-arm64 --target cpmimage-review gui-check -j3
cmake -S source/prototype -B build-x86-64 -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=x86_64 -DCMAKE_CXX_COMPILER=x86_64-linux-gnu-g++ -DCMAKE_PREFIX_PATH=/usr/lib/x86_64-linux-gnu/cmake -DQT_HOST_PATH=/usr -DCMAKE_BUILD_TYPE=Release -DCPMWB_VERSION=2.5.0 -DCPMWB_BUILD_CHANNEL=Preview -DCPMWB_BUILD_COMMIT=05bfe1ad21c78c879d276c19955b477838808ad9
cmake --build build-x86-64 --target cpmimage-review gui-check -j3
