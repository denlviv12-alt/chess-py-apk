[app]
title = Chess Review Python
package.name = chessreviewpy
package.domain = org.denlviv.chessreviewpy
source.dir = src
source.include_exts = py,png,jpg,kv,atlas
version = 1.0
requirements = python3==3.11.10,kivy==2.3.0,chess,requests,urllib3,chardet,idna
orientation = portrait
fullscreen = 0
android.permissions = INTERNET
android.api = 34
android.minapi = 24
android.ndk = 27.3.13750724
android.ndk_api = 24
android.build_tools_version = 34.0.0
android.accept_sdk_license = True
p4a.branch = master

[buildozer]
log_level = 2
warn_on_root = 1
