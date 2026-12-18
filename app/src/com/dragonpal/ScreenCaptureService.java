package com.dragonpal;

import android.app.Notification;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.PixelFormat;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.Image;
import android.media.ImageReader;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.util.Base64;
import android.util.DisplayMetrics;
import android.view.WindowManager;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;

/** Holds a MediaProjection and, on demand, snapshots the screen for the dragon to see. */
public class ScreenCaptureService extends Service {

    public static final String ACTION_START = "com.dragonpal.START";
    public static final String ACTION_CAPTURE = "com.dragonpal.CAPTURE";
    public static final String ACTION_STOP = "com.dragonpal.STOP";

    public static volatile boolean hasProjection = false;

    private final Object captureLock = new Object();
    private MediaProjection projection;
    private ImageReader reader;
    private VirtualDisplay display;
    private int width, height, dpi;
    private Handler h;
    private Bitmap cachedFrame;
    private int activeSessionId = 0;
    private int latestStartId = 0;

    @Override
    public void onCreate() {
        super.onCreate();
        HandlerThread ht = new HandlerThread("capture");
        ht.start();
        h = new Handler(ht.getLooper());
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null) {
            stopSelfResult(startId);
            return START_NOT_STICKY;
        }
        String a = intent.getAction();
        if (ACTION_START.equals(a)) {
            int mySession;
            synchronized (captureLock) {
                latestStartId = startId;
                mySession = ++activeSessionId;
            }
            try {
                startProjectionForeground();
            } catch (Exception e) {
                DragonBus.post("Couldn't start screen view: " + e.getMessage());
                int stopId = -1;
                synchronized (captureLock) {
                    if (activeSessionId == mySession) {
                        teardown();
                        stopId = latestStartId;
                    }
                }
                if (stopId > 0) stopSelfResult(stopId);
                return START_NOT_STICKY;
            }
            int code = intent.getIntExtra("code", 0);
            Intent data = intent.getParcelableExtra("data");
            setup(code, data, mySession);
        } else if (ACTION_CAPTURE.equals(a)) {
            boolean active;
            synchronized (captureLock) {
                latestStartId = startId;
                active = hasProjection;
            }
            if (active) {
                h.post(this::captureAndAnalyze);
            } else {
                stopSelfResult(startId);
            }
        } else if (ACTION_STOP.equals(a)) {
            int stopId;
            synchronized (captureLock) {
                latestStartId = startId;
                activeSessionId++;
                teardown();
                stopId = latestStartId;
            }
            stopSelfResult(stopId);
        } else {
            boolean active;
            synchronized (captureLock) {
                latestStartId = startId;
                active = hasProjection;
            }
            if (!active) {
                stopSelfResult(startId);
            }
        }
        return START_NOT_STICKY;
    }

    private void startProjectionForeground() {
        Notification n = Notif.build(this, "Screen viewing on");
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(2, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION);
        } else {
            startForeground(2, n);
        }
    }

    private void setup(int code, Intent data, int sessionId) {
        try {
            synchronized (captureLock) {
                if (activeSessionId != sessionId) return;
                teardown();
                DisplayMetrics dm = new DisplayMetrics();
                ((WindowManager) getSystemService(Context.WINDOW_SERVICE)).getDefaultDisplay().getRealMetrics(dm);
                width = dm.widthPixels;
                height = dm.heightPixels;
                dpi = dm.densityDpi;
                MediaProjectionManager mpm = (MediaProjectionManager) getSystemService(MEDIA_PROJECTION_SERVICE);
                projection = mpm.getMediaProjection(code, data);
                final MediaProjection activeProj = projection;
                projection.registerCallback(new MediaProjection.Callback() {
                    @Override
                    public void onStop() {
                        int stopId = -1;
                        synchronized (captureLock) {
                            if (activeSessionId != sessionId || projection != activeProj) return;
                            teardown();
                            stopId = latestStartId;
                        }
                        if (stopId > 0) stopSelfResult(stopId);
                    }

                    @Override
                    public void onCapturedContentResize(int newWidth, int newHeight) {
                        if (newWidth <= 0 || newHeight <= 0) return;
                        synchronized (captureLock) {
                            if (activeSessionId != sessionId || projection != activeProj || display == null) return;
                            resizeCaptureLocked(newWidth, newHeight);
                        }
                    }
                }, h);
                reader = ImageReader.newInstance(width, height, PixelFormat.RGBA_8888, 2);
                display = projection.createVirtualDisplay("dragon-eye", width, height, dpi,
                        DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, reader.getSurface(), null, null);
                hasProjection = true;
            }
        } catch (Exception e) {
            DragonBus.post("Couldn't start screen view: " + e.getMessage());
            int stopId = -1;
            synchronized (captureLock) {
                if (activeSessionId == sessionId) {
                    teardown();
                    stopId = latestStartId;
                }
            }
            if (stopId > 0) stopSelfResult(stopId);
        }
    }

    @Override
    public void onConfigurationChanged(Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        if (Build.VERSION.SDK_INT >= 34 || !hasProjection) return;
        DisplayMetrics dm = new DisplayMetrics();
        ((WindowManager) getSystemService(Context.WINDOW_SERVICE)).getDefaultDisplay().getRealMetrics(dm);
        synchronized (captureLock) {
            if (display == null) return;
            resizeCaptureLocked(dm.widthPixels, dm.heightPixels);
        }
    }

    private void resizeCaptureLocked(int newW, int newH) {
        if (newW <= 0 || newH <= 0 || (newW == width && newH == height)) return;
        width = newW;
        height = newH;
        ImageReader oldReader = reader;
        reader = ImageReader.newInstance(width, height, PixelFormat.RGBA_8888, 2);
        display.resize(width, height, dpi);
        display.setSurface(reader.getSurface());
        if (oldReader != null) {
            try { oldReader.close(); } catch (Exception ignored) {}
        }
        if (cachedFrame != null) {
            cachedFrame.recycle();
            cachedFrame = null;
        }
    }

    private void captureAndAnalyze() {
        try {
            MemoryStore m = new MemoryStore(this);
            String vpid = m.effectiveVisionProviderId();
            ModelCatalog.Preset vp = ModelCatalog.byId(vpid);
            String vbase = m.effectiveVisionBaseUrl();
            String vkey = m.effectiveVisionApiKey();
            if (m.visionModel().isEmpty()) {
                DragonBus.post("No vision model is set, so I can't see the screen. Pick a vision model in settings.");
                return;
            }
            if (vbase.isEmpty()) {
                DragonBus.post("No vision Base URL is configured in settings.");
                return;
            }
            if (vp.requiresKey && vkey.isEmpty() && !ModelCatalog.isLocalUrl(vbase)) {
                DragonBus.post("Add an API key for your vision provider (" + vp.label + ") first.");
                return;
            }

            Bitmap bmp = grabFrameWithRetry();
            if (bmp == null) {
                DragonBus.post("Couldn't grab the screen yet. Try again in a moment.");
                return;
            }
            Bitmap toSend = bmp;
            int maxW = 1280;
            if (bmp.getWidth() > maxW) {
                int nh = (int) (bmp.getHeight() * ((float) maxW / bmp.getWidth()));
                toSend = Bitmap.createScaledBitmap(bmp, maxW, nh, true);
            }
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            toSend.compress(Bitmap.CompressFormat.PNG, 70, bos);
            String b64 = Base64.encodeToString(bos.toByteArray(), Base64.NO_WRAP);
            if (toSend != bmp) toSend.recycle();
            bmp.recycle();

            String prompt = "You are looking at the user's screen right now. In your dragon voice, "
                    + "react to what's on screen: briefly say what you see and give ONE short, helpful "
                    + "or fun suggestion or comment. 1-2 sentences max.";

            AiClient.vision(m, b64, prompt, new AiClient.Callback() {
                @Override public void onResult(String t) {
                    DragonBus.post(t);
                }
                @Override public void onError(String e) {
                    DragonBus.post("Error: " + e);
                }
            });
        } catch (Exception e) {
            DragonBus.post("Screen view error: " + e.getMessage());
        }
    }

    private Bitmap grabFrameWithRetry() {
        for (int attempt = 0; attempt < 6; attempt++) {
            Bitmap fresh;
            synchronized (captureLock) {
                fresh = grabFrame();
                if (fresh != null) {
                    if (cachedFrame != null) cachedFrame.recycle();
                    cachedFrame = fresh.copy(Bitmap.Config.ARGB_8888, false);
                    return fresh;
                }
            }
            try { Thread.sleep(50); } catch (InterruptedException ignored) { break; }
        }
        synchronized (captureLock) {
            if (cachedFrame != null && !cachedFrame.isRecycled()) {
                return cachedFrame.copy(Bitmap.Config.ARGB_8888, false);
            }
        }
        return null;
    }

    private Bitmap grabFrame() {
        if (reader == null) return null;
        Image image = null;
        try {
            image = reader.acquireLatestImage();
            if (image == null) return null;
            Image.Plane plane = image.getPlanes()[0];
            ByteBuffer buf = plane.getBuffer();
            int pixelStride = plane.getPixelStride();
            int rowStride = plane.getRowStride();
            int rowPadding = rowStride - pixelStride * width;
            int bw = width + rowPadding / pixelStride;
            Bitmap full = Bitmap.createBitmap(bw, height, Bitmap.Config.ARGB_8888);
            full.copyPixelsFromBuffer(buf);
            Bitmap cropped = Bitmap.createBitmap(full, 0, 0, width, height);
            if (full != cropped) full.recycle();
            return cropped;
        } finally {
            if (image != null) image.close();
        }
    }

    private void teardown() {
        synchronized (captureLock) {
            hasProjection = false;
            try { if (display != null) display.release(); } catch (Exception ignored) {}
            try { if (reader != null) reader.close(); } catch (Exception ignored) {}
            try { if (projection != null) projection.stop(); } catch (Exception ignored) {}
            if (cachedFrame != null) {
                cachedFrame.recycle();
                cachedFrame = null;
            }
            display = null; reader = null; projection = null;
        }
    }

    @Override
    public void onDestroy() {
        teardown();
        if (h != null) h.getLooper().quitSafely();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }
}
