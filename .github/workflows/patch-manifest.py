#!/usr/bin/env python3
"""Declare the permissions MeasureT actually uses in the generated manifest.

The android/ project is regenerated from the Capacitor template on every CI run, so an
edit to AndroidManifest.xml cannot be committed -- it is applied here, after
`npx cap add android` and before Gradle builds.

Only what the app really needs is added, because a WebView refuses a browser API unless the
host app itself holds the matching Android permission:

  * ACCESS_FINE_LOCATION -- `navigator.geolocation`, read by the elevation / altitude
    screens and the one-tap "Measure a person's height" button;
  * CAMERA -- `getUserMedia`, which the AR object-height and AR person-height modes start
    on the rear camera (`video.facingMode = 'environment'`);
  * com.android.vending.BILLING -- Google Play Billing for tips in the Play copy.

This script also adds the Play install check (window.PlayInstall) to the generated Android
project and patches the template MainActivity to register it on the WebView. MeasureT
ships one page to three places: Google Play, the sideloaded APK, and the browser. A copy
installed from Play takes tips through Google Play Billing; the other two keep the Stripe
card pages.

The compass, level and unit tools are pure sensors and need no permission at all.
"""
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
MANIFEST = os.path.join(ROOT, 'android', 'app', 'src', 'main', 'AndroidManifest.xml')

PERMISSIONS = [
    'android.permission.ACCESS_FINE_LOCATION',
    'android.permission.ACCESS_COARSE_LOCATION',
    'android.permission.CAMERA',
    # Google Play Billing for tips in the copy installed from Play.
    'com.android.vending.BILLING',
]

# The manifest also gets <uses-feature> entries so Play does not treat the missing
# hardware as a reason to filter the app out of a device's listing.
FEATURES = [
    ('android.hardware.location.gps', 'false'),
    ('android.hardware.sensor.compass', 'false'),
    ('android.hardware.camera', 'false'),
    ('android.hardware.camera.autofocus', 'false'),
]

with open(os.path.join(ROOT, 'capacitor.config.json')) as f:
    APP_ID = json.load(f).get('appId', 'com.CompassEDC.myapp')
PKG_PATH = APP_ID.replace('.', '/')
JAVA_DIR = os.path.join(ROOT, 'android', 'app', 'src', 'main', 'java', PKG_PATH)
MAIN_ACTIVITY = os.path.join(JAVA_DIR, 'MainActivity.java')

PLAY_INSTALL_JAVA = """package %s;

import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Build;
import android.webkit.JavascriptInterface;

public class PlayInstall {
    private final Context ctx;

    public PlayInstall(Context ctx) {
        this.ctx = ctx.getApplicationContext();
    }

    @JavascriptInterface
    public boolean isPlay() {
        try {
            PackageManager pm = ctx.getPackageManager();
            String installer;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                installer = pm.getInstallSourceInfo(ctx.getPackageName()).getInstallingPackageName();
            } else {
                installer = pm.getInstallerPackageName(ctx.getPackageName());
            }
            return "com.android.vending".equals(installer);
        } catch (Exception e) {
            return false;
        }
    }
}
""" % APP_ID

MAIN_ACTIVITY_JAVA = """package %s;

import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    private void attachPlayInstall() {
        try {
            if (getBridge() != null && getBridge().getWebView() != null) {
                getBridge().getWebView().addJavascriptInterface(new PlayInstall(this), "PlayInstall");
            }
        } catch (Exception ignored) {
        }
    }

    @Override
    public void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        attachPlayInstall();
    }

    @Override
    public void onResume() {
        super.onResume();
        attachPlayInstall();
    }
}
""" % APP_ID


def patch_manifest() -> int:
    if not os.path.exists(MANIFEST):
        sys.exit('FATAL: %s missing \u2014 run `npx cap add android` first.' % MANIFEST)

    src = open(MANIFEST).read()
    inserted = 0
    for perm in PERMISSIONS:
        if perm in src:
            print('already present: %s' % perm)
            continue
        src, n = re.subn(
            r'(<manifest[^>]*>)',
            r'\g<1>\n    <uses-permission android:name="%s" />' % perm,
            src, count=1)
        if n == 0:
            sys.exit('FATAL: no <manifest> tag in %s\n--- head ---\n%s' % (MANIFEST, src[:500]))
        inserted += 1

    for name, required in FEATURES:
        if name in src:
            print('already present: %s' % name)
            continue
        src, n = re.subn(
            r'(<manifest[^>]*>)',
            r'\g<1>\n    <uses-feature android:name="%s" android:required="%s" />' % (name, required),
            src, count=1)
        if n == 0:
            sys.exit('FATAL: no <manifest> tag in %s' % MANIFEST)
        inserted += 1

    open(MANIFEST, 'w').write(src)
    print('inserted %d declaration(s) into %s' % (inserted, MANIFEST))
    return 0


def patch_play_install():
    if not os.path.isdir(JAVA_DIR):
        sys.exit('FATAL: %s missing - run `npx cap add android` first.' % JAVA_DIR)
    with open(os.path.join(JAVA_DIR, 'PlayInstall.java'), 'w') as f:
        f.write(PLAY_INSTALL_JAVA)
    with open(MAIN_ACTIVITY, 'w') as f:
        f.write(MAIN_ACTIVITY_JAVA)
    print('Play install check written to %s' % os.path.relpath(JAVA_DIR, ROOT))


if __name__ == '__main__':
    patch_manifest()
    patch_play_install()
    raise SystemExit(0)
