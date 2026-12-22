# Changelog

## [0.1.2](https://github.com/try-auroraview/auroraview-maya/compare/auroraview-maya-v0.1.1...auroraview-maya-v0.1.2) (2026-12-22)


### Bug Fixes

* upload assets during release replay ([4d17b04](https://github.com/try-auroraview/auroraview-maya/commit/4d17b045a14c44e5e4c5de1ff15e80ad7f137bd2))
* upload assets during release replay ([429b393](https://github.com/try-auroraview/auroraview-maya/commit/429b393cc32f73ce6aa90cac7e9df33b1163baef))
* validate adapter artifacts on release runner ([0d3eb93](https://github.com/try-auroraview/auroraview-maya/commit/0d3eb930104d5696bfd4bb5e0c9f4ef05e96a5fe))
* validate adapter artifacts on release runner ([a2cbcfd](https://github.com/try-auroraview/auroraview-maya/commit/a2cbcfd67b83a4c02d9a9bb8c8c4683353bc475c))

## [0.1.1](https://github.com/try-auroraview/auroraview-maya/compare/auroraview-maya-v0.1.0...auroraview-maya-v0.1.1) (2026-12-22)


### Features

* **contract:** add host-adapter and render-backend contracts ([8b4c527](https://github.com/try-auroraview/auroraview-maya/commit/8b4c52735755b5ce1c64d20c715711f798b7a527))
* create Maya child frontends before first show ([#9](https://github.com/try-auroraview/auroraview-maya/issues/9)) ([c08d9d0](https://github.com/try-auroraview/auroraview-maya/commit/c08d9d0115c286892854e85fb7e70a6f33317a79))
* initial project setup with comprehensive tests and CI/CD ([31bbc7c](https://github.com/try-auroraview/auroraview-maya/commit/31bbc7cd6bef87a8c40696cd714cc1817970c0d3))
* mount existing frontends in native Maya panels ([22848ef](https://github.com/try-auroraview/auroraview-maya/commit/22848efdb73bfa4d429e42b74e5c74b3cd07f993))
* **thread-safety:** add DCC thread-safe utilities and WebView dcc_mode support ([99e8d09](https://github.com/try-auroraview/auroraview-maya/commit/99e8d09b93560dc958870796aefa0d0b9941711f))
* **thread-safety:** add deadlock prevention and timeout protection ([bd36c0a](https://github.com/try-auroraview/auroraview-maya/commit/bd36c0a345fecbc1fa3f3d9674a3ba76f43a50ed))
* **utils:** add thread dispatcher for DCC main thread execution ([6b2bd2e](https://github.com/try-auroraview/auroraview-maya/commit/6b2bd2eb4caf08aa5ec3410558b169b6e8970cc9))


### Bug Fixes

* complete prebuilt frontend integration in Maya ([0b1f6f1](https://github.com/try-auroraview/auroraview-maya/commit/0b1f6f106f289d3ba8cd697fa6d8016a282e6a1b))
* launch mayapy containers from the CI runner ([007d738](https://github.com/try-auroraview/auroraview-maya/commit/007d7384a3ad1e5d3005a79be55a3160cae19300))
* support replaying component releases ([6e309d7](https://github.com/try-auroraview/auroraview-maya/commit/6e309d7775b8469e72b6488c899ea709635b1b01))
* trigger releases for component tags ([daa7bff](https://github.com/try-auroraview/auroraview-maya/commit/daa7bff65d92f5758906124204b3c130bd5bdd59))


### Code Refactoring

* reconcile Maya runtime with host frontend contracts ([2acb6d9](https://github.com/try-auroraview/auroraview-maya/commit/2acb6d9a001fa74b7f0ad2fc9f14259a5bc95631))
* register Maya through Core and defer Qt imports ([8e5aaba](https://github.com/try-auroraview/auroraview-maya/commit/8e5aaba04a1841565a616c4ca3580f56056165b1))
* register Maya through Core and defer Qt imports ([d420d5c](https://github.com/try-auroraview/auroraview-maya/commit/d420d5c4f35932e40b04d1601c8e11341d59ceee)), refs [#11](https://github.com/try-auroraview/auroraview-maya/issues/11)
* restructure architecture and consolidate platform-specific implementations ([b2a1391](https://github.com/try-auroraview/auroraview-maya/commit/b2a139185b5edd6340605b3b29be48792f2e0fe4))
* use Core runtime and Qt lifecycle contracts ([0236e15](https://github.com/try-auroraview/auroraview-maya/commit/0236e159d4ca101fb831e49b540a00be49f9544e))


### Documentation

* **dcc:** add thread safety sections and Substance Painter integration ([a4cddcd](https://github.com/try-auroraview/auroraview-maya/commit/a4cddcd308d9552301e2d2c6c7a42b03ed366e50))
* record Maya Python 3.7 GUI acceptance ([#8](https://github.com/try-auroraview/auroraview-maya/issues/8)) ([a75f2cf](https://github.com/try-auroraview/auroraview-maya/commit/a75f2cfa5bed66c9c600f0dacb0b4d8ede4643eb))
