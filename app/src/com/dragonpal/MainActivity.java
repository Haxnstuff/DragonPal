package com.dragonpal;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.media.projection.MediaProjectionManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.text.InputType;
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
    private Button btnStart;

    private String currentProviderId = "openrouter_free";
    private boolean providerSpinnerReady = false;
    private boolean visionSpinnerReady = false;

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

        currentProviderId = mem.providerId();

        name.setText(mem.dragonName());
        baseurl.setText(mem.baseUrl());
        model.setText(mem.model(), false);
        visionmodel.setText(mem.visionModel(), false);
        visionbaseurl.setText(mem.visionBaseUrl(), false);
        visionkey.setText(mem.visionApiKey());
        roaming.setChecked(mem.roaming());
        ttsEnabled.setChecked(mem.ttsEnabled());
        typedReactions.setChecked(mem.typedReactionsEnabled());

        setupModelDropdowns();
        setupVisionProvider();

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
        findViewById(R.id.btn_save).setOnClickListener(v -> save());
        btnStart.setOnClickListener(v -> toggleDragon());
        findViewById(R.id.btn_chat).setOnClickListener(v -> openChat());
        findViewById(R.id.btn_access).setOnClickListener(v -> openAccessibility());
        findViewById(R.id.btn_screen).setOnClickListener(v -> requestCapture());
        findViewById(R.id.btn_reset).setOnClickListener(v -> {
            mem.resetMemory();
            Toast.makeText(this, "Memory reset. Dragon forgot everything.", Toast.LENGTH_SHORT).show();
        });

        if (Build.VERSION.SDK_INT >= 33) {
            requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 100);
        }
        updateStartButton();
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
        visionbaseurl.setAdapter(new ArrayAdapter<>(this,
                android.R.layout.simple_dropdown_item_1line, ModelCatalog.BASE_URLS));
    }

    private void applyVisionProvider(int pos) {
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
        mem.setApiKeyForId(currentProviderId, apikey.getText().toString().trim());
        ModelCatalog.Preset p = ModelCatalog.preset(position);
        currentProviderId = p.id;
        mem.setProviderId(p.id);
        providerHint.setText(p.hint);
        apikey.setText(mem.apiKeyForId(p.id));
        setChatModels(p.id);

        if (visionprovider.getSelectedItemPosition() == 0) {
            visionmodel.setAdapter(new ModelTagAdapter(this, Arrays.asList(ModelCatalog.VISION_MODELS), p.id));
        }
        if (!"custom".equals(p.id)) {
            baseurl.setText(p.baseUrl);
            mem.setBaseUrl(p.baseUrl);
            model.setText(p.defaultChat, false);
            mem.setModel(p.defaultChat);
            if (visionprovider.getSelectedItemPosition() == 0) {
                visionbaseurl.setText("", false);
                visionmodel.setText(p.defaultVision, false);
                mem.setVisionBaseUrl("");
                mem.setVisionModel(p.defaultVision);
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

    private void save() {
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
        mem.setVisionApiKey(visionkey.getText().toString().trim());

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
        Toast.makeText(this, "Saved", Toast.LENGTH_SHORT).show();
    }

    private void refreshModels() {
        save();
        String pid = mem.providerId();
        String base = mem.baseUrl();
        String key = mem.apiKey();
        status.setText("Fetching models...");
        AiClient.fetchModels(pid, base, key, new AiClient.ModelsCallback() {
            @Override public void onResult(List<String> chatModels, List<String> visionModels) {
                runOnUiThread(() -> {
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
                runOnUiThread(() -> status.setText("Model refresh failed: " + err));
            }
        });
    }

    private void testConnection() {
        save();
        String err = checkProviderReady();
        if (err != null) {
            status.setText(err);
            return;
        }
        status.setText("Testing connection...");
        AiClient.test(mem, new AiClient.Callback() {
            @Override public void onResult(String t) {
                runOnUiThread(() -> status.setText("Connected. Model: " + mem.model()));
            }
            @Override public void onError(String e) {
                runOnUiThread(() -> status.setText("Connection failed: " + e));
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
        save();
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
        } catch (Exception e) {
            status.setText("Couldn't start dragon: " + e.getMessage());
        }
    }

    private void updateStartButton() {
        btnStart.setText(DragonOverlayService.isRunning ? "Stop dragon overlay" : "Start dragon overlay");
    }

    private void openChat() {
        startActivity(new Intent(this, ChatActivity.class));
    }

    private void openAccessibility() {
        startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS));
        Toast.makeText(this, "Enable \"Dragon Pal\" in Accessibility.", Toast.LENGTH_LONG).show();
    }

    private void requestCapture() {
        MediaProjectionManager mpm = (MediaProjectionManager) getSystemService(MEDIA_PROJECTION_SERVICE);
        startActivityForResult(mpm.createScreenCaptureIntent(), REQ_CAPTURE);
    }

    @Override
    protected void onActivityResult(int req, int result, Intent data) {
        super.onActivityResult(req, result, data);
        if (req == REQ_OVERLAY) {
            if (Settings.canDrawOverlays(this)) launchOverlay();
            else status.setText("Overlay permission denied.");
        } else if (req == REQ_CAPTURE && result == RESULT_OK && data != null) {
            Intent i = new Intent(this, ScreenCaptureService.class);
            i.setAction(ScreenCaptureService.ACTION_START);
            i.putExtra("code", result);
            i.putExtra("data", data);
            if (Build.VERSION.SDK_INT >= 26) {
                startForegroundService(i);
            } else {
                startService(i);
            }
            status.setText("Screen viewing enabled. Use the eye button on the dragon.");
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
        updateStartButton();
        refreshStatus();
    }
}
