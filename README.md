# GigaEdge for Home Assistant OS (experimental)

Community packaging of the [GigaEdge SDK](https://github.com/salute-developers/giga-edge-sdk) for amd64. No private Home Assistant data, credentials, or addresses are included.

The initial version is an isolated **text-mode pilot** using the upstream virtual house. It does not get a Home Assistant token, mount HA configuration, or control real devices. GitHub Actions compiles the software and tests it in a container without internet access. Do not install until that build and test are green. An image published by the workflow may need its package visibility set to Public before HAOS can pull it. Only then add this repository URL to the Home Assistant Apps store, install GigaEdge Offline Pilot, start it manually, and inspect its resource use. It can be stopped or uninstalled without changing HA devices.

The audio and real-home integration are a subsequent step, after validation. The upstream SDK and weights are MIT; model files retain their upstream notices and licenses. No claim is made that this experimental packaging has been validated on actual HAOS hardware until that test is completed.
