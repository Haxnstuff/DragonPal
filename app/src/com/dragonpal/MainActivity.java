package com.dragonpal;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.media.projection.MediaProjectionManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.View;
import android.view.ViewGroup;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.AutoCompleteTextView;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import java.util.Arrays;
import java.util.List;

public class MainActivity extends Activity {

    private static final int REQ_OVERLAY = 1;
    private static final int REQ_CAPTURE = 2;

    private MemoryStore mem;
    private EditText name, baseurl, apikey, visionkey;
    private AutoCompleteTextView model, visionmodel, visionbaseurl;
    private Spinner provider, visionprovider;
    private CheckBox showKey, roaming, ttsEnabled, typedReactions;
    private TextView providerHint, status;
    private Button btnStart, btnScreen;

    private String currentProviderId = "openrouter_free";
    private boolean providerSpinnerReady = false;
    private boolean visionSpinnerReady = false;
    private boolean captureStarting = false;
    private boolean updatingVisionFields = false;
    private int refreshSeq = 0;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        setContentView(R.layout.activity_main);
        mem = new MemoryStore(this);

        name = findViewById(R.id.name);
        baseurl = findViewById(R.id.baseurl);
        apikey = findViewById(R.id.apikey);
        visionbaseurl = findViewById(R.id.visionbaseurl);
        visionkey = findViewById(R.id.visionkey);
        visionprovider = findViewById(R.id.visionprovider);
        model = findViewById(R.id.model);
        visionmodel = findViewById(R.id.visionmodel);
        provider = findViewById(R.id.provider);
        providerHint = findViewById(R.id.provider_hint);
        showKey = findViewById(R.id.showkey);
        roaming = findViewById(R.id.roaming);
        ttsEnabled = findViewById(R.id.tts_enabled);
        typedReactions = findViewById(R.id.typed_reactions);
        status = findViewById(R.id.status);
        btnStart = findViewById(R.id.btn_start);
        btnScreen = findViewById(R.id.btn_screen);

        currentProviderId = mem.providerId();

        updatingVisionFields = true;
        try {
            name.setText(mem.dragonName());
            baseurl.setText(mem.baseUrl());
            model.setText(mem.model(), false);
            visionmodel.setText(mem.visionModel(), false);
            visionbaseurl.setText(mem.visionBaseUrl(), false);
            visionkey.setText(mem.visionApiKey());
        } finally {
            updatingVisionFields = false;
        }
        roaming.setChecked(mem.roaming());
        ttsEnabled.setChecked(mem.ttsEnabled());
        typedReactions.setChecked(mem.typedReactionsEnabled());

        setupModelDropdowns();
        setupVisionProvider();

        baseurl.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
            @Override public void afterTextChanged(Editable s) {
                if (updatingVisionFields) return;
                int vpos = visionprovider.getSelectedItemPosition();
                boolean followsChat = (vpos == 0)
                        || (vpos > 0 && "custom".equals(ModelCatalog.preset(vpos - 1).id));
                if (followsChat && visionbaseurl.getText().toString().trim().isEmpty()) {
                    if (!visionkey.getText().toString().isEmpty()) {
                        visionkey.setText("");
                    }
                    if (!mem.visionApiKey().isEmpty()) {
                        mem.setVisionApiKey("");
                    }
                }
            }
        });

        int idx = ModelCatalog.indexOfId(currentProviderId);
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this,
                android.R.layout.simple_spinner_item, ModelCatalog.PROVIDERS);
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        provider.setAdapter(adapter);
        provider.setSelection(idx);
        apikey.setText(mem.apiKeyForId(currentProviderId));
        setChatModels(currentProviderId);
        providerHint.setText(ModelCatalog.byId(currentProviderId).hint);

        provider.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> p, View v, int position, long id) {
                if (!providerSpinnerReady) {
                    providerSpinnerReady = true;
                    return;
                }
                onProviderChanged(position);
            }
            @Override public void onNothingSelected(AdapterView<?> p) {}
        });

        showKey.setOnCheckedChangeListener((button, checked) -> {
            int t = checked
                    ? InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD
                    : InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD;
            apikey.setInputType(t);
            visionkey.setInputType(t);
            apikey.setSelection(apikey.getText().length());
            visionkey.setSelection(visionkey.getText().length());
        });

        roaming.setOnCheckedChangeListener((button, checked) -> {
            mem.setRoaming(checked);
            if (DragonOverlayService.isRunning) {
                Intent i = new Intent(this, DragonOverlayService.class);
                i.setAction(DragonOverlayService.ACTION_UPDATE_ROAMING);
                i.putExtra("roaming", checked);
                startService(i);
            }
        });

        findViewById(R.id.btn_refresh_models).setOnClickListener(v -> refreshModels());
        findViewById(R.id.btn_test).setOnClickListener(v -> testConnection());
        findViewById(R.id.btn_save).setOnClickListener(v -> save(true));
        btnStart.setOnClickListener(v -> toggleDragon());
        findViewById(R.id.btn_chat).setOnClickListener(v -> openChat());
        findViewById(R.id.btn_access).setOnClickListener(v -> openAccessibility());
        btnScreen.setOnClickListener(v -> toggleCapture());
        findViewById(R.id.btn_reset).setOnClickListener(v -> {
            mem.resetMemory();
            Toast.makeText(this, "Memory reset. Dragon forgot everything.", Toast.LENGTH_SHORT).show();
        });

        if (Build.VERSION.SDK_INT >= 33) {
            requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 100);
        }
        updateButtons();
        refreshStatus();
    }

    private void setupModelDropdowns() {
        model.setThreshold(1);
        model.setOnClickListener(v -> model.showDropDown());
        visionmodel.setThreshold(1);
        visionmodel.setOnClickListener(v -> visionmodel.showDropDown());
        visionmodel.setAdapter(new ModelTagAdapter(this, Arrays.asList(ModelCatalog.VISION_MODELS), mem.effectiveVisionProviderId()));
    }

    private void setChatModels(String providerId) {
        List<String> models = ModelCatalog.chatModels(providerId);
        model.setAdapter(new ModelTagAdapter(this, models, providerId));
    }

    private void setupVisionProvider() {
        String[] labels = ModelCatalog.visionProviderLabels();
        ArrayAdapter<String> va = new ArrayAdapter<>(this,
                android.R.layout.simple_spinner_item, labels);
        va.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        visionprovider.setAdapter(va);

        String vpid = mem.visionProviderId();
        int sel = "same".equals(vpid) ? 0 : ModelCatalog.indexOfId(vpid) + 1;
        visionprovider.setSelection(sel);
        visionprovider.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> p, View v, int position, long id) {
                if (!visionSpinnerReady) {
                    visionSpinnerReady = true;
                    return;
                }
                applyVisionProvider(position);
            }
            @Override public void onNothingSelected(AdapterView<?> p) {}
        });

        visionbaseurl.setThreshold(1);
        visionbaseurl.setOnClickListener(v -> visionbaseurl.showDropDown());
        visionbaseurl.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
            @Override public void afterTextChanged(Editable s) {
                if (updatingVisionFields) return;
                if (!visionkey.getText().toString().isEmpty()) {
                    visionkey.setText("");
                }
                if (!mem.visionApiKey().isEmpty()) {
                    mem.setVisionApiKey("");
                }
            }
        });
        visionbaseurl.setAdapter(new ArrayAdapter<>(this,
                android.R.layout.simple_dropdown_item_1line, ModelCatalog.BASE_URLS));
    }

    private void applyVisionProvider(int pos) {
        refreshSeq++;
        updatingVisionFields = true;
        try {
            visionkey.setText("");
            mem.setVisionApiKey("");
            if (pos == 0) {
                visionbaseurl.setText("", false);
                ModelCatalog.Preset cp = ModelCatalog.byId(currentProviderId);
                visionmodel.setText(cp.defaultVision, false);
                visionmodel.setAdapter(new ModelTagAdapter(this, Arrays.asList(ModelCatalog.VISION_MODELS), currentProviderId));
                return;
            }
            ModelCatalog.Preset vp = ModelCatalog.preset(pos - 1);
            if (!"custom".equals(vp.id)) {
                visionbaseurl.setText(vp.baseUrl, false);
                visionmodel.setText(vp.defaultVision, false);
                visionmodel.setAdapter(new ModelTagAdapter(this, Arrays.asList(ModelCatalog.VISION_MODELS), vp.id));
            } else {
                visionbaseurl.setText("", false);
                visionmodel.setAdapter(new ModelTagAdapter(this, Arrays.asList(ModelCatalog.VISION_MODELS), vp.id));
            }
        } finally {
            updatingVisionFields = false;
        }
    }

    /** Dropdown adapter showing FREE / $ tags in dropdown rows while keeping raw model IDs for selection. */
    private static class ModelTagAdapter extends ArrayAdapter<String> {
        private final String providerId;

        ModelTagAdapter(Context c, List<String> models, String providerId) {
            super(c, android.R.layout.simple_dropdown_item_1line, models);
            this.providerId = providerId;
        }

        private View tagRow(int position, View view) {
            if (view instanceof TextView) {
                TextView tv = (TextView) view;
                String id = getItem(position);
                if (id != null) {
                    if (ModelCatalog.isFreeModel(id, providerId)) {
                        tv.setText(id + "   FREE");
                    } else if (ModelCatalog.isPaid(id)) {
                        tv.setText(id + "   $");
                    } else {
                        tv.setText(id);
                    }
                }
            }
            return view;
        }

        @Override
        public View getView(int position, View convertView, ViewGroup parent) {
            return tagRow(position, super.getView(position, convertView, parent));
        }

        @Override
        public View getDropDownView(int position, View convertView, ViewGroup parent) {
            return tagRow(position, super.getDropDownView(position, convertView, parent));
        }
    }

    private void onProviderChanged(int position) {
        refreshSeq++;
        mem.setApiKeyForId(currentProviderId, apikey.getText().toString().trim());
        ModelCatalog.Preset p = ModelCatalog.preset(position);
        currentProviderId = p.id;
        mem.setProviderId(p.id);
        providerHint.setText(p.hint);
        apikey.setText(mem.apiKeyForId(p.id));
        setChatModels(p.id);

        if (visionprovider.getSelectedItemPosition() == 0) {
            visionmodel.setAdapter(new ModelTagAdapter(this, Arrays.asList(ModelCatalog.VISION_MODELS), p.id));
            visionkey.setText("");
            mem.setVisionApiKey("");
        }
        if (!"custom".equals(p.id)) {
            baseurl.setText(p.baseUrl);
            mem.setBaseUrl(p.baseUrl);
            model.setText(p.defaultChat, false);
            mem.setModel(p.defaultChat);
            if (visionprovider.getSelectedItemPosition() == 0) {
                updatingVisionFields = true;
                try {
                    visionbaseurl.setText("", false);
                    visionmodel.setText(p.defaultVision, false);
                    mem.setVisionBaseUrl("");
                    mem.setVisionModel(p.defaultVision);
                } finally {
                    updatingVisionFields = false;
                }
            }
        }
        refreshStatus();
    }

    private String checkProviderReady() {
        ModelCatalog.Preset p = ModelCatalog.byId(mem.providerId());
        String base = mem.baseUrl();
        if (base.isEmpty()) return "Enter a Base URL first.";
        if (p.requiresKey && mem.apiKey().isEmpty() && !ModelCatalog.isLocalUrl(base)) {
            return "Add your API key for " + p.label + " first.";
        }
        return null;
    }

    private void save(boolean showToast) {
        String oldOrigin = mem.effectiveVisionOrigin();
        String oldVKey = mem.visionApiKey();

        int idx = provider.getSelectedItemPosition();
        ModelCatalog.Preset p = ModelCatalog.preset(idx);
        currentProviderId = p.id;
        mem.setProviderId(p.id);
        mem.setDragonName(name.getText().toString().trim());
        mem.setBaseUrl(baseurl.getText().toString().trim());
        mem.setApiKeyForId(p.id, apikey.getText().toString().trim());
        mem.setModel(model.getText().toString().trim());

        int vidx = visionprovider.getSelectedItemPosition();
        String vpid = vidx <= 0 ? "same" : ModelCatalog.preset(vidx - 1).id;
        mem.setVisionProviderId(vpid);
        mem.setVisionModel(visionmodel.getText().toString().trim());
        mem.setVisionBaseUrl(visionbaseurl.getText().toString().trim());

        String newOrigin = mem.effectiveVisionOrigin();
        String vkey = visionkey.getText().toString().trim();
        if (!vkey.isEmpty() && vkey.equals(oldVKey) && !oldOrigin.isEmpty() && !oldOrigin.equals(newOrigin)) {
            vkey = "";
            visionkey.setText("");
        }
        mem.setVisionApiKey(vkey);

        boolean roamOn = roaming.isChecked();
        mem.setRoaming(roamOn);
        mem.setTtsEnabled(ttsEnabled.isChecked());
        mem.setTypedReactionsEnabled(typedReactions.isChecked());

        if (DragonOverlayService.isRunning) {
            Intent i = new Intent(this, DragonOverlayService.class);
            i.setAction(DragonOverlayService.ACTION_UPDATE_ROAMING);
            i.putExtra("roaming", roamOn);
            startService(i);
        }
        if (showToast) {
            Toast.makeText(this, "Saved", Toast.LENGTH_SHORT).show();
        }
    }

    private void refreshModels() {
        save(false);
        final int seq = ++refreshSeq;
        String pid = mem.providerId();
        String base = mem.baseUrl();
        String key = mem.apiKey();
        status.setText("Fetching models...");
        AiClient.fetchModels(pid, base, key, new AiClient.ModelsCallback() {
            @Override public void onResult(List<String> chatModels, List<String> visionModels) {
                runOnUiThread(() -> {
                    if (isFinishing() || isDestroyed() || seq != refreshSeq) return;
                    if (!pid.equals(currentProviderId) || !base.equals(baseurl.getText().toString().trim())) return;
                    model.setAdapter(new ModelTagAdapter(MainActivity.this, chatModels, pid));
                    if (!chatModels.isEmpty() && model.getText().toString().trim().isEmpty()) {
                        model.setText(chatModels.get(0), false);
                    }
                    if (visionprovider.getSelectedItemPosition() == 0 && !visionModels.isEmpty()) {
                        visionmodel.setAdapter(new ModelTagAdapter(MainActivity.this, visionModels, pid));
                    }
                    status.setText("Loaded " + chatModels.size() + " models for " + ModelCatalog.byId(pid).label + ".");
                });
            }

            @Override public void onError(String err) {
                runOnUiThread(() -> {
                    if (isFinishing() || isDestroyed() || seq != refreshSeq) return;
                    if (!pid.equals(currentProviderId) || !base.equals(baseurl.getText().toString().trim())) return;
                    status.setText("Model refresh failed: " + err);
                });
            }
        });
    }

    private void testConnection() {
        save(false);
        String err = checkProviderReady();
        if (err != null) {
            status.setText(err);
            return;
        }
        status.setText("Testing connection...");
        AiClient.test(mem, new AiClient.Callback() {
            @Override public void onResult(String t) {
                runOnUiThread(() -> {
                    if (isFinishing() || isDestroyed()) return;
                    status.setText("Connected. Model: " + mem.model());
                });
            }
            @Override public void onError(String e) {
                runOnUiThread(() -> {
                    if (isFinishing() || isDestroyed()) return;
                    status.setText("Connection failed: " + e);
                });
            }
        });
    }

    private void toggleDragon() {
        if (DragonOverlayService.isRunning) {
            Intent i = new Intent(this, DragonOverlayService.class);
            i.setAction(DragonOverlayService.ACTION_STOP);
            startService(i);
            btnStart.setText("Start dragon overlay");
            status.setText("Dragon stopped.");
            return;
        }
        startDragon();
    }

    private void startDragon() {
        save(false);
        String err = checkProviderReady();
        if (err != null) {
            status.setText(err);
            return;
        }
        if (!Settings.canDrawOverlays(this)) {
            startActivityForResult(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                    Uri.parse("package:" + getPackageName())), REQ_OVERLAY);
        } else {
            launchOverlay();
        }
    }

    private void launchOverlay() {
        try {
            Intent i = new Intent(this, DragonOverlayService.class);
            if (Build.VERSION.SDK_INT >= 26) {
                startForegroundService(i);
            } else {
                startService(i);
            }
            btnStart.setText("Stop dragon overlay");
            status.setText("Dragon is roaming. Tap it to chat.");
            Toast.makeText(this, "Dragon released!", Toast.LENGTH_SHORT).show();
            btnStart.postDelayed(() -> {
                if (!isFinishing() && !isDestroyed()) {
                    updateButtons();
                    refreshStatus();
                }
            }, 600);
        } catch (Exception e) {
            status.setText("Couldn't start dragon: " + e.getMessage());
            updateButtons();
        }
    }

    private void updateButtons() {
        btnStart.setText(DragonOverlayService.isRunning ? "Stop dragon overlay" : "Start dragon overlay");
        btnScreen.setText((ScreenCaptureService.hasProjection || captureStarting)
                ? "Stop screen viewing" : "Enable screen viewing");
    }

    private void openChat() {
        startActivity(new Intent(this, ChatActivity.class));
    }

    private void openAccessibility() {
        startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS));
        Toast.makeText(this, "Enable \"Dragon Pal\" in Accessibility.", Toast.LENGTH_LONG).show();
    }

    private void toggleCapture() {
        if (ScreenCaptureService.hasProjection || captureStarting) {
            captureStarting = false;
            Intent i = new Intent(this, ScreenCaptureService.class);
            i.setAction(ScreenCaptureService.ACTION_STOP);
            startService(i);
            btnScreen.setText("Enable screen viewing");
            status.setText("Screen viewing stopped.");
            btnScreen.postDelayed(() -> {
                if (!isFinishing() && !isDestroyed()) updateButtons();
            }, 300);
            return;
        }
        requestCapture();
    }

    private void requestCapture() {
        MediaProjectionManager mpm = (MediaProjectionManager) getSystemService(MEDIA_PROJECTION_SERVICE);
        startActivityForResult(mpm.createScreenCaptureIntent(), REQ_CAPTURE);
    }

    @Override
    protected void onActivityResult(int req, int result, Intent data) {
        super.onActivityResult(req, result, data);
        if (req == REQ_OVERLAY) {
            if (Settings.canDrawOverlays(this)) {
                launchOverlay();
            } else {
                status.setText("Overlay permission denied.");
                updateButtons();
            }
        } else if (req == REQ_CAPTURE && result == RESULT_OK && data != null) {
            captureStarting = true;
            Intent i = new Intent(this, ScreenCaptureService.class);
            i.setAction(ScreenCaptureService.ACTION_START);
            i.putExtra("code", result);
            i.putExtra("data", data);
            if (Build.VERSION.SDK_INT >= 26) {
                startForegroundService(i);
            } else {
                startService(i);
            }
            btnScreen.setText("Stop screen viewing");
            status.setText("Screen viewing enabled. Use the eye button on the dragon.");
            btnScreen.postDelayed(() -> {
                captureStarting = false;
                if (!isFinishing() && !isDestroyed()) updateButtons();
            }, 600);
        } else if (req == REQ_CAPTURE) {
            captureStarting = false;
            updateButtons();
            status.setText("Screen capture permission denied.");
        }
    }

    private void refreshStatus() {
        String err = mem.lastError();
        if (!err.isEmpty()) {
            status.setText("Dragon error: " + err);
            return;
        }
        boolean overlay = Settings.canDrawOverlays(this);
        ModelCatalog.Preset p = ModelCatalog.byId(mem.providerId());
        String authState;
        if (!p.requiresKey || ModelCatalog.isLocalUrl(mem.baseUrl())) {
            authState = "no API key needed";
        } else {
            authState = mem.apiKey().isEmpty() ? "no API key" : "API key set";
        }
        status.setText((overlay ? "Overlay ready" : "Overlay not granted") + "  |  " + p.label + " (" + authState + ")");
    }

    @Override
    protected void onResume() {
        super.onResume();
        updateButtons();
        refreshStatus();
    }
}
