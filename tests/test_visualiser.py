"""The visualiser trial: the sound line between the root helper and the app, the engine kept as
its own library file beside the app's thin layer, and where the button is offered."""
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / 'app/src/main/java/dev/dmgaudio/fix'
SDK = ROOT / '.build/sdk'
LIBS = ROOT / 'app/src/main/jniLibs/arm64-v8a'
APK = ROOT / 'build/Ayaneo-Audio-Tweaks.apk'

HARNESS = r'''
package dev.dmgaudio.fix;
public final class SoundHarness {
    static void check(boolean ok, String what) { if (!ok) throw new AssertionError(what); }
    public static void main(String[] args) {
        short[] frame = {0, 1, -1, 1000, -1000, 32767, -32768, 12345};
        short[] back = Spectrum.parseSound(EchoTap.soundLine(frame, 0, frame.length, 0).trim());
        check(java.util.Arrays.equals(frame, back), "without a lift the samples come back as they were");
        short[] part = Spectrum.parseSound(EchoTap.soundLine(frame, 3, 2, 0));
        check(part.length == 2 && part[0] == 1000 && part[1] == -1000, "only the asked part is sent");
        short[] lifted = Spectrum.parseSound(EchoTap.soundLine(frame, 0, frame.length, 20));
        check(lifted[3] == 10000 && lifted[4] == -10000, "20 dB is ten times");
        check(lifted[5] == 32767 && lifted[6] == -32768 && lifted[7] == 32767, "and it stops at full scale, no wrap");
        check(Spectrum.parseSound("levels -54 -54") == null && Spectrum.parseSound("pcm ") == null
                && Spectrum.parseSound("pcm !!") == null && Spectrum.parseSound("pcm QQ==") == null,
                "anything else, a broken line or half a sample is no sound");
        check(Spectrum.parseLevels(EchoTap.soundLine(frame, 0, frame.length, 0)) == null, "a sound line is never read as levels");
        check(!EchoTap.parseSound("add 3", false) && EchoTap.parseSound("add 3", true), "other lines leave the choice");
        check(EchoTap.parseSound("pcm 1", false) && !EchoTap.parseSound("pcm 0", true) && !EchoTap.parseSound("pcm 2", false),
                "pcm 1 turns the sound on, pcm 0 off");
        check(EchoTap.parseAdd("pcm 1", 4.5) == 4.5, "and the bars' lift is not moved by it");
        check(VisualiserEngine.onTrial("dmg"), "the trial is on the DMG");
        for (String other : new String[]{"evo", "smini", "ace", "fitelite", "s2pro", "ds", "unknown", "", "PocketDMG"})
            check(!VisualiserEngine.onTrial(other), "and on no other profile: " + other);
        check(!VisualiserEngine.onTrial(null), "nor before the device is known");
        // Presets: which files count, their names, and moving through them.
        check(VisualiserPresets.preset("Geiss - Swirl.milk") && VisualiserPresets.preset("A.MILK")
                && !VisualiserPresets.preset("a.milk2") && !VisualiserPresets.preset("readme.txt") && !VisualiserPresets.preset(null),
                "a preset is a .milk file");
        check(VisualiserPresets.picture("cells.JPG") && VisualiserPresets.picture("a.png") && !VisualiserPresets.picture("a.milk"),
                "pictures are told from presets");
        check(VisualiserPresets.title("Geiss - Swirl.milk").equals("Geiss - Swirl"), "the name shown has no .milk");
        check(VisualiserPresets.step(0, 3, 1) == 1 && VisualiserPresets.step(2, 3, 1) == 0 && VisualiserPresets.step(0, 3, -1) == 2,
                "left and right go round the ends");
        check(VisualiserPresets.step(-1, 3, 1) == 0 && VisualiserPresets.step(-1, 3, -1) == 2 && VisualiserPresets.step(0, 0, 1) == -1,
                "from none the first or the last; nothing in an empty folder");
        for (int count = 2; count < 6; count++) for (int index = 0; index < count; index++) for (int pick = 0; pick < 40; pick++) {
            int other = VisualiserPresets.other(index, count, pick);
            check(other >= 0 && other < count && other != index, "random is always another preset");
        }
        check(VisualiserPresets.other(0, 1, 7) == 0 && VisualiserPresets.other(0, 0, 7) == -1 && VisualiserPresets.other(-1, 4, 6) == 2,
                "one preset is itself, none is none, from none any");
        java.util.List<VisualiserPresets.Entry> list = new java.util.ArrayList<>();
        check(VisualiserPresets.find(list, "x") == -1, "an empty folder has no last preset");
        list.add(new VisualiserPresets.Entry("a.milk", "doc:a", 10));
        list.add(new VisualiserPresets.Entry("b.milk", "doc:b", 10));
        check(VisualiserPresets.find(list, "b.milk") == 1 && VisualiserPresets.find(list, "gone.milk") == 0,
                "the preset shown last comes back; the first when it is gone");
        check(VisualiserPresets.safeName("../../x.png").equals("_.._.._x.png") && VisualiserPresets.safeName("a b-1.jpg").equals("a b-1.jpg"),
                "a picture's name cannot leave the cache folder");
        check(VisualiserPresets.cpuPercent(50, 1000) == 5 && VisualiserPresets.cpuPercent(10, 0) == 0, "processor use in per cent of one core");
        String usage = VisualiserPresets.usage(11, 340, 29.6, 2.34, 5, 12, 61800, 48400, -340, true);
        check(usage.equals("Preset 12 / 340\n30 FPS · 2.3 ms\nApp CPU 5 %\nCPU 62 °C\nGPU 12 % · 48 °C\nBattery 340 mA · on charge"), usage);
        String bare = VisualiserPresets.usage(-1, 0, 60, 2, 3, null, null, null, null, false);
        check(bare.equals("60 FPS · 2.0 ms\nApp CPU 3 %"), "a reading the device does not give is left out: " + bare);
        check(VisualiserPresets.usage(0, 1, 30, 1, 1, null, null, 50000, null, false).endsWith("GPU 50 °C"), "the temperature alone still shows");
        check(!usage.contains("Heat") && !bare.contains("Heat"), "no heat level");
        check(VisualiserPresets.fps(60) == 60 && VisualiserPresets.fps(30) == 30 && VisualiserPresets.fps(0) == 30 && VisualiserPresets.fps(120) == 30,
                "30 or 60 pictures a second, nothing else");
        // Temperatures from the helper.
        String[] names = {"cpu-1-0", "cpuss-0", "gpuss-0", "gpuss-1", "skin-msm-therm", null};
        int[] temps = {58400, 70000, 46500, 51300, 99000, 99999};
        check(EchoTap.hottest(names, temps, "cpu") == 70000 && EchoTap.hottest(names, temps, "gpu") == 51300
                && EchoTap.hottest(names, temps, "npu") == -1, "the hottest sensor of a kind; -1 for none");
        int[] heat = Spectrum.parseHeat(EchoTap.heatLine(70000, -1));
        check(heat != null && heat[0] == 70000 && heat[1] == -1, "the heat line comes back");
        check(Spectrum.parseHeat("heat 1") == null && Spectrum.parseHeat("heat a b") == null && Spectrum.parseHeat("levels 1 2") == null
                && Spectrum.parseLevels(EchoTap.heatLine(1, 2)) == null && Spectrum.parseSound(EchoTap.heatLine(1, 2)) == null,
                "and is never taken for anything else");
        // The browser follows the folder's own subfolders.
        java.util.List<VisualiserPresets.Entry> tree = new java.util.ArrayList<>();
        tree.add(new VisualiserPresets.Entry("Zed.milk", "d:z", 1, ""));
        tree.add(new VisualiserPresets.Entry("b.milk", "d:b", 1, "stock"));
        tree.add(new VisualiserPresets.Entry("A.milk", "d:a", 1, "stock"));
        tree.add(new VisualiserPresets.Entry("deep.milk", "d:d", 1, "milkdrop/old/v1"));
        tree.add(new VisualiserPresets.Entry("m.milk", "d:m", 1, "Milkdrop2"));
        java.util.Collections.sort(tree, VisualiserPresets.ORDER);
        check(tree.get(0).document.equals("d:z") && tree.get(1).document.equals("d:d") && tree.get(2).document.equals("d:m")
                && tree.get(3).document.equals("d:a") && tree.get(4).document.equals("d:b"), "by folder, then by name, case ignored");
        java.util.List<VisualiserPresets.Row> top = VisualiserPresets.rows(tree, "");
        check(top.size() == 4 && "milkdrop".equals(top.get(0).folder) && "Milkdrop2".equals(top.get(1).folder)
                && "stock".equals(top.get(2).folder) && top.get(3).folder == null && top.get(3).label.equals("Zed") && top.get(3).preset == 0,
                "subfolders first, each once, then the folder's own presets");
        java.util.List<VisualiserPresets.Row> mid = VisualiserPresets.rows(tree, "milkdrop");
        check(mid.size() == 1 && "milkdrop/old".equals(mid.get(0).folder) && mid.get(0).label.equals("old"),
                "a folder with presets only deeper down still leads to them, and milkdrop is not Milkdrop2");
        java.util.List<VisualiserPresets.Row> stock = VisualiserPresets.rows(tree, "stock");
        check(stock.size() == 2 && stock.get(0).preset == 3 && stock.get(1).preset == 4, "a folder's presets point at the list");
        check(VisualiserPresets.rowOf(stock, 4, null) == 1 && VisualiserPresets.rowOf(stock, 0, null) == 0
                && VisualiserPresets.rowOf(top, 3, "stock") == 2 && VisualiserPresets.rowOf(top, -1, null) == 0,
                "it stands on the preset that shows, or on the folder just left");
        check(VisualiserPresets.parent("milkdrop/old/v1").equals("milkdrop/old") && VisualiserPresets.parent("stock").equals("")
                && VisualiserPresets.parent("").equals(""), "B goes up one folder");
        // A preset that took the engine down is passed over.
        java.util.Set<String> skipped = new java.util.HashSet<>(java.util.Arrays.asList("milkdrop/old/v1/deep.milk", "Milkdrop2/m.milk"));
        check(VisualiserPresets.allowed(tree, skipped, 1, 1) == 3 && VisualiserPresets.allowed(tree, skipped, 2, -1) == 0
                && VisualiserPresets.allowed(tree, skipped, 0, 1) == 0, "forwards and backwards to the next one that is not skipped");
        for (VisualiserPresets.Entry entry : tree) skipped.add(entry.path());
        check(VisualiserPresets.allowed(tree, skipped, 0, 1) == -1 && VisualiserPresets.allowed(tree, new java.util.HashSet<>(), -1, 1) == -1,
                "none when all are skipped or there is none");
        // Favourites, hidden presets and the browser's own folders.
        java.util.Set<String> stars = new java.util.HashSet<>(java.util.Arrays.asList("stock/A.milk", "Zed.milk", "gone.milk"));
        java.util.Set<String> hid = new java.util.HashSet<>(java.util.Arrays.asList("Milkdrop2/m.milk"));
        java.util.Set<String> crashed = new java.util.HashSet<>(java.util.Arrays.asList("stock/b.milk"));
        java.util.Set<String> none = new java.util.HashSet<>();
        java.util.List<VisualiserPresets.Row> home = VisualiserPresets.rows(tree, "", stars, hid, crashed);
        check(home.size() == 7 && VisualiserPresets.FAVOURITES_FOLDER.equals(home.get(0).folder)
                && VisualiserPresets.HIDDEN_FOLDER.equals(home.get(1).folder) && VisualiserPresets.CRASHED_FOLDER.equals(home.get(2).folder)
                && "milkdrop".equals(home.get(3).folder), "Favourites, Hidden and Crashed come first at the top");
        for (VisualiserPresets.Row row : home) check(!VisualiserPresets.SETTINGS_FOLDER.equals(row.folder), "the settings are no row of the browser");
        java.util.List<VisualiserPresets.Row> plain = VisualiserPresets.rows(tree, "", none, none, none);
        check(plain.size() == 4 && "milkdrop".equals(plain.get(0).folder), "an empty Favourites, Hidden or Crashed is not listed");
        check(VisualiserPresets.rows(tree, "stock", stars, hid, crashed).size() == 2, "and only at the top");
        java.util.List<VisualiserPresets.Row> starred = VisualiserPresets.rows(tree, VisualiserPresets.FAVOURITES_FOLDER, stars, hid, crashed);
        check(starred.size() == 2 && starred.get(0).preset == 0 && starred.get(1).preset == 3, "Favourites lists the starred presets that are still there");
        check(VisualiserPresets.rows(tree, VisualiserPresets.HIDDEN_FOLDER, stars, hid, crashed).get(0).preset == 2, "Hidden lists the hidden ones");
        java.util.List<VisualiserPresets.Row> broken = VisualiserPresets.rows(tree, VisualiserPresets.CRASHED_FOLDER, stars, hid, crashed);
        check(broken.size() == 1 && broken.get(0).preset == 4 && VisualiserPresets.folderTitle(VisualiserPresets.CRASHED_FOLDER).equals("Crashed")
                && VisualiserPresets.folderTitle(VisualiserPresets.SETTINGS_FOLDER).equals("Visualisation Settings"), "Crashed lists the ones that took the engine down");
        // The lists know a preset by its place inside the folder, so they hold when the folder is chosen again.
        check(tree.get(3).path().equals("stock/A.milk") && tree.get(0).path().equals("Zed.milk"), "the place inside the folder");
        java.util.Set<String> old = new java.util.HashSet<>(java.util.Arrays.asList("d:a", "d:z", "primary:else/x.milk", "stock/b.milk"));
        java.util.Set<String> moved = VisualiserPresets.byPlace(old, tree);
        check(moved.equals(new java.util.HashSet<>(java.util.Arrays.asList("stock/A.milk", "Zed.milk", "primary:else/x.milk", "stock/b.milk"))),
                "lists kept by the file's address before 0.12.5 go over to places; anything else stays: " + moved);
        check(VisualiserPresets.byPlace(moved, tree).equals(moved) && VisualiserPresets.place("d:m", tree).equals("Milkdrop2/m.milk")
                && VisualiserPresets.place("x", tree).equals("x") && VisualiserPresets.place(null, tree) == null, "once, and the preset shown last too");
        // "Preset borders: Hidden" clears the two border sizes and nothing else.
        String bordered = "[preset00]\nob_size=0.010000\n ib_size = 0.5\nob_r=1.0\nper_frame_1=ob_size=0.2*bass;\nwave_a=1\n";
        check(VisualiserPresets.noBorders(bordered).equals("[preset00]\nob_size=0\n ib_size =0\nob_r=1.0\nper_frame_1=ob_size=0.2*bass;\nwave_a=1\n")
                && VisualiserPresets.noBorders(null) == null, VisualiserPresets.noBorders(bordered));
        // The three lists as a file, and back; a file of another kind is refused and nothing is taken away.
        String file = VisualiserPresets.listsText(stars, hid, crashed);
        check(file.equals(VisualiserPresets.LISTS_HEAD + "\nfavourite\tZed.milk\nfavourite\tgone.milk\nfavourite\tstock/A.milk\nhidden\tMilkdrop2/m.milk\ncrashed\tstock/b.milk\n"), file);
        java.util.Set<String> f = new java.util.HashSet<>(java.util.Arrays.asList("kept.milk")), h = new java.util.HashSet<>(), c = new java.util.HashSet<>();
        check(VisualiserPresets.addLists(file, f, h, c) == 5 && f.size() == 4 && f.contains("kept.milk") && h.equals(hid) && c.equals(crashed), "read back, added to what is there");
        check(VisualiserPresets.addLists("something else\nfavourite\tx", f, h, c) == -1 && VisualiserPresets.addLists(null, f, h, c) == -1 && f.size() == 4,
                "a file of another kind changes nothing");
        check(VisualiserPresets.addLists(VisualiserPresets.LISTS_HEAD + "\r\nother\tx\nfavourite\t\nnotab\nhidden\ty.milk\r\n", f, h, c) == 1 && h.contains("y.milk"),
                "lines it does not know are passed over");
        // The user's own buttons for the visualiser.
        check(VisualiserShortcut.allowed(102) && VisualiserShortcut.allowed(19) && !VisualiserShortcut.allowed(24) && !VisualiserShortcut.allowed(25)
                && !VisualiserShortcut.allowed(4) && !VisualiserShortcut.allowed(3) && !VisualiserShortcut.allowed(26), "controller buttons only: no volume, Back, Home or power key");
        int[] both = VisualiserShortcut.parse("103,102");
        check(both.length == 2 && both[0] == 102 && both[1] == 103 && VisualiserShortcut.label(both).equals("L1 + R1"), "two buttons, in order");
        check(VisualiserShortcut.parse("").length == 0 && VisualiserShortcut.parse(null).length == 0 && VisualiserShortcut.parse("102,102").length == 0
                && VisualiserShortcut.parse("24").length == 0 && VisualiserShortcut.parse("96,97,99").length == 0 && VisualiserShortcut.parse("x").length == 0,
                "anything else stored is no combination");
        check(VisualiserShortcut.store(java.util.Arrays.asList(103, 102)).equals("102,103") && VisualiserShortcut.store(java.util.Arrays.asList(108)).equals("108")
                && VisualiserShortcut.store(java.util.Arrays.asList(24, 102)).equals("") && VisualiserShortcut.store(new java.util.ArrayList<Integer>()).equals(""), "what is stored");
        java.util.Set<Integer> held = new java.util.HashSet<>(java.util.Arrays.asList(102));
        check(!VisualiserShortcut.complete(held, both), "one of two is not it");
        held.add(103);
        check(VisualiserShortcut.complete(held, both) && !VisualiserShortcut.complete(held, new int[0]), "both held is; no combination never is");
        held.add(96);
        check(!VisualiserShortcut.complete(held, both), "with a third button held it is something else");
        check(VisualiserPresets.parent(VisualiserPresets.FAVOURITES_FOLDER).equals("") && VisualiserPresets.folderTitle(VisualiserPresets.HIDDEN_FOLDER).equals("Hidden")
                && VisualiserPresets.folderTitle("").equals("Presets") && VisualiserPresets.folderTitle("a/b").equals("a/b"), "their names and the way up");
        check(VisualiserPresets.rowOf(home, 0, null) == 6 && VisualiserPresets.rowOf(home, -1, VisualiserPresets.CRASHED_FOLDER) == 2, "standing on a row still works with them");
        for (int pick = 0; pick < 20; pick++) {
            check(VisualiserPresets.favourite(tree, stars, none, 0, pick) == 3, "auto change on favourites goes to another favourite");
            check(VisualiserPresets.favourite(tree, stars, new java.util.HashSet<>(java.util.Arrays.asList("stock/A.milk")), 0, pick) == 0,
                    "a hidden or skipped favourite is passed over; the only one left stays");
        }
        check(VisualiserPresets.favourite(tree, none, none, 0, 3) == -1 && VisualiserPresets.favourite(tree, stars, none, 1, 0) >= 0, "none without favourites");
        // The settings inside the visualiser.
        int settings = VisualiserPresets.SETTING_NAMES.length;
        check(settings == 11 && VisualiserPresets.SETTING_KEYS.length == settings && VisualiserPresets.SETTING_VALUES.length == settings
                && VisualiserPresets.SETTING_LABELS.length == settings && VisualiserPresets.SETTING_DEFAULTS.length == settings
                && VisualiserPresets.SETTING_KINDS.length == settings, "eleven settings, complete");
        for (int setting = 0; setting < settings; setting++) {
            int own = VisualiserPresets.SETTING_DEFAULTS[setting], value = own;
            int[] values = VisualiserPresets.SETTING_VALUES[setting];
            check(VisualiserPresets.value(setting, own) == own && VisualiserPresets.value(setting, -77) == own, "anything else stored is the default");
            if (VisualiserPresets.SETTING_KINDS[setting] == VisualiserPresets.SLIDER) {
                // A slider: lowest, highest, step. It stops at its ends, and every step is a value it keeps.
                check(values.length == 3 && values[2] > 0 && (values[1] - values[0]) % values[2] == 0 && (own - values[0]) % values[2] == 0, "a whole number of steps");
                check(VisualiserPresets.next(setting, values[1], 1) == values[1] && VisualiserPresets.next(setting, values[0], -1) == values[0], "held at the ends");
                check(VisualiserPresets.value(setting, values[0] + 1) == (values[2] == 1 ? values[0] + 1 : own), "a value between two steps is not kept");
                int steps = VisualiserPresets.sliderSteps(setting);
                for (int at = 0; at <= steps; at++) {
                    int there = VisualiserPresets.sliderValue(setting, at);
                    check(VisualiserPresets.sliderAt(setting, there) == at && VisualiserPresets.value(setting, there) == there
                            && !VisualiserPresets.settingValue(setting, there).isEmpty(), "every place of the slider is a value with a name");
                }
                check(VisualiserPresets.sliderValue(setting, steps + 5) == values[1] && VisualiserPresets.sliderValue(setting, -5) == values[0], "never past the ends");
            } else {
                check(values.length == VisualiserPresets.SETTING_LABELS[setting].length, "a label for each choice");
                check(VisualiserPresets.SETTING_KINDS[setting] != VisualiserPresets.SWITCH || values.length == 2, "a switch has two");
                for (int i = 0; i < values.length; i++) value = VisualiserPresets.next(setting, value, 1);
                check(value == own, "the choices go round");
                check(VisualiserPresets.next(setting, VisualiserPresets.next(setting, value, 1), -1) == value, "and back");
            }
        }
        check(VisualiserPresets.settingLine(VisualiserPresets.AUTO_MODE, 0).equals("Auto change: Off")
                && VisualiserPresets.settingLine(VisualiserPresets.AUTO_SECONDS, 30).equals("Auto change every: 30 s")
                && VisualiserPresets.settingLine(VisualiserPresets.BLEND_TENTHS, 15).equals("Blend: 1.5 s")
                && VisualiserPresets.settingLine(VisualiserPresets.SLEEP_MINUTES, 0).equals("Sleep timer: Off")
                && VisualiserPresets.settingLine(VisualiserPresets.SCALE_DOWN, 2).equals("Quality: Half")
                && VisualiserPresets.settingLine(VisualiserPresets.PICTURES, 30).equals("Pictures a second: 30")
                && VisualiserPresets.settingLine(VisualiserPresets.BEAT_TENTHS, 10).equals("Beat sensitivity: 1.0 x")
                && VisualiserPresets.settingLine(VisualiserPresets.BORDERS, 1).equals("Preset borders: Shown")
                && VisualiserPresets.settingLine(VisualiserPresets.CUT_TENTHS, 0).equals("Change on beats: Off")
                && VisualiserPresets.settingLine(VisualiserPresets.MESH, 48).equals("Mesh detail: Normal")
                && VisualiserPresets.settingLine(VisualiserPresets.ASPECT, 1).equals("Aspect correction: On"),
                "as before by default: auto change off, 30 s, blend 1.5 s, no sleep timer (his word 2026-12-25), half resolution, 30 pictures, "
                + "the engine's own beat sensitivity, borders shown, no change on beats, the mesh of 48, aspect correction on");
        // What was chosen in 0.12.4 is still a value: 15 s to 2 min, blend off to 3 s, 5 to 30 min, low and high.
        for (int kept : new int[]{15, 30, 60, 120}) check(VisualiserPresets.value(VisualiserPresets.AUTO_SECONDS, kept) == kept, "auto change time kept");
        for (int kept : new int[]{0, 15, 30}) check(VisualiserPresets.value(VisualiserPresets.BLEND_TENTHS, kept) == kept, "blend kept");
        for (int kept : new int[]{0, 5, 15, 30}) check(VisualiserPresets.value(VisualiserPresets.SLEEP_MINUTES, kept) == kept, "sleep timer kept");
        for (int kept : new int[]{5, 10, 20}) check(VisualiserPresets.value(VisualiserPresets.BEAT_TENTHS, kept) == kept, "beat sensitivity kept");
        check(VisualiserPresets.settingValue(VisualiserPresets.AUTO_SECONDS, 150).equals("2 min 30 s") && VisualiserPresets.settingValue(VisualiserPresets.AUTO_SECONDS, 300).equals("5 min")
                && VisualiserPresets.settingValue(VisualiserPresets.BLEND_TENTHS, 0).equals("Off") && VisualiserPresets.settingValue(VisualiserPresets.BLEND_TENTHS, 50).equals("5 s")
                && VisualiserPresets.settingValue(VisualiserPresets.SLEEP_MINUTES, 90).equals("1 h 30 min") && VisualiserPresets.settingValue(VisualiserPresets.SLEEP_MINUTES, 120).equals("2 h")
                && VisualiserPresets.settingValue(VisualiserPresets.BEAT_TENTHS, 25).equals("2.5 x"), "a slider's value as the user reads it");
        check(VisualiserPresets.meshHeight(32) == 24 && VisualiserPresets.meshHeight(48) == 32 && VisualiserPresets.meshHeight(96) == 64, "the mesh sizes");
        check(VisualiserPresets.SETTING_KEYS[VisualiserPresets.PICTURES].equals(VisualiserPresets.FPS), "the 60 chosen in 0.12.3 is kept");
        check(VisualiserPresets.page(0, 100, 9, 1) == 9 && VisualiserPresets.page(95, 100, 9, 1) == 99 && VisualiserPresets.page(4, 100, 9, -1) == 0
                && VisualiserPresets.page(0, 0, 9, 1) == 0 && VisualiserPresets.page(3, 10, 0, 1) == 4, "a page on and back, held at the ends");
        System.out.println("ok");
    }
}
'''


class VisualiserTests(unittest.TestCase):
    def test_sound_line_and_trial_gate(self):
        if not (SDK / 'platforms/android-35/android.jar').exists():
            self.skipTest('Android SDK not present')
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            source = directory / 'src/dev/dmgaudio/fix'
            source.mkdir(parents=True)
            for name in ('Spectrum.java', 'EqResponse.java', 'EchoTap.java', 'EqPrefs.java', 'VisualiserEngine.java',
                         'VisualiserPresets.java', 'VisualiserShortcut.java'):
                shutil.copy(JAVA / name, source / name)
            (source / 'RootClient.java').write_text(
                'package dev.dmgaudio.fix; final class RootClient { static final class Result { int exitCode; boolean timedOut; String output = ""; }'
                ' RootClient(android.content.Context c) {}'
                ' Result spectrumTap() { return new Result(); } Process startSpectrumTap(int trim) throws java.io.IOException { return null; } }')
            (source / 'SoundHarness.java').write_text(HARNESS)
            classes = directory / 'classes'
            boot = f"{SDK}/build-tools/android-15/core-lambda-stubs.jar:{SDK}/platforms/android-35/android.jar"
            compiled = subprocess.run(['java', 'com.sun.tools.javac.Main', '-source', '8', '-target', '8', '-Xlint:-options',
                                       '-bootclasspath', boot, '-d', str(classes), *map(str, source.glob('*.java'))],
                                      capture_output=True, text=True)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            run = subprocess.run(['java', '-cp', f"{classes}:{SDK}/platforms/android-35/android.jar",
                                  'dev.dmgaudio.fix.SoundHarness'], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn('ok', run.stdout)

    def test_the_sound_is_sent_only_while_the_visualiser_asks(self):
        tap = (JAVA / 'EchoTap.java').read_text()
        self.assertIn('private static volatile boolean sound;', tap)  # Off until asked.
        # The sound and the temperatures both sit inside the one "if (sound)".
        self.assertIn('if (sound) {\n                    write(out, soundLine(frame, FRAME - HOP, HOP, offset + added));\n'
                      '                    if (hops++ % HEAT_EVERY == 0) write(out, heat());\n                }', tap)
        self.assertEqual(tap.count('heat()'), 2)  # Its definition and that one call.
        spectrum = (JAVA / 'Spectrum.java').read_text()
        self.assertIn('boolean soundWanted = sound != null;', spectrum)
        window = (JAVA / 'Visualiser.java').read_text()
        self.assertLess(window.index('Spectrum.sound(this);'), window.index('Spectrum.listen(context, this);'))
        close = window[window.index('void close(boolean back)'):]
        self.assertIn('Spectrum.sound(null);', close)
        self.assertIn('Spectrum.stop(this);', close)
        # The backend's own gate for the helper is untouched: no new command, no new permission.
        manifest = (ROOT / 'app/src/main/AndroidManifest.xml').read_text()
        self.assertNotIn('RECORD_AUDIO', manifest)
        self.assertIn("*) fail 'Usage: spectrum-tap check|run [level -16..16]';;",
                      (ROOT / 'app/src/main/assets/payload/dmgaudio.sh').read_text())

    def test_the_window_leaves_the_app_underneath_in_front_and_draws_only_while_shown(self):
        window = (JAVA / 'Visualiser.java').read_text()
        self.assertIn('TYPE_APPLICATION_OVERLAY', window)
        # It holds the controller while it shows (asked for 2026-12-25), so it is focusable.
        self.assertNotIn('FLAG_NOT_FOCUSABLE', window)
        self.assertIn('fps = VisualiserPresets.setting(preferences, VisualiserPresets.PICTURES);', window)
        self.assertIn('handler.postDelayed(this, 1000 / fps);', window)
        self.assertIn('RENDERMODE_WHEN_DIRTY', window)
        self.assertIn('if (!shown || surface == null) return;', window)
        self.assertIn('if (state == SCREEN_STATE_OFF) post(() -> close(false));', window)
        # The engine is given up on its own thread before the window goes.
        close = window[window.index('void close(boolean back)'):]
        self.assertLess(close.index('VisualiserEngine.destroy(engine)'), close.index('windows.removeView(root)'))
        self.assertIn('reader.shutdownNow();', close)
        self.assertIn('handler.removeCallbacksAndMessages(null);', close)  # Usage readings and auto change stop too.
        # The graphics chip is waited for only while the usage panel shows.
        self.assertIn('if (timing) android.opengl.GLES30.glFinish();', window)

    def test_the_controller_and_touch(self):
        window = (JAVA / 'Visualiser.java').read_text()
        keys = window[window.index('private boolean key(KeyEvent event)'):window.index('private void showList()')]
        outside = keys[keys.index('switch (code) {'):]
        for code, action in (('KEYCODE_DPAD_LEFT', 'step(-1)'), ('KEYCODE_DPAD_RIGHT', 'step(1)'),
                             ('KEYCODE_DPAD_UP', 'random()'), ('KEYCODE_DPAD_DOWN', 'toggleUsage()'),
                             ('KEYCODE_BUTTON_Y', 'star(current)'), ('KEYCODE_BUTTON_X', 'hide(current)')):
            part = outside[outside.index('case KeyEvent.' + code):]
            self.assertIn(action, part[:part.index('return true;')], code)
        self.assertIn('boolean start = code == KeyEvent.KEYCODE_BUTTON_START;', keys)
        # His button map of 2026-12-25: Select the browser, Start "Visualisation Settings", A auto change.
        self.assertIn('boolean select = code == KeyEvent.KEYCODE_BUTTON_SELECT;', keys)
        self.assertIn('if (select) {\n            if (!down) showList();', keys)
        self.assertIn('if (start) {\n            if (!down) showMenu();', keys)
        self.assertIn('if (choose) {\n            if (first) toggleAuto();', keys)
        self.assertIn('if (!down) close(true);', keys)
        # In the browser B goes up a folder before it leaves, and Start leaves at once.
        self.assertIn('if (listFolder.isEmpty()) hideList(); else browse(VisualiserPresets.parent(listFolder), listFolder);', keys)
        # There L1 and R1 jump a page, and left and right too.
        self.assertIn("if (down) page(code == KeyEvent.KEYCODE_BUTTON_L1 ? -1 : 1);", keys)
        self.assertIn("if (down) page(code == KeyEvent.KEYCODE_DPAD_LEFT ? -1 : 1);", keys)
        # In "Visualisation Settings" up and down pick the row, left, right and A change it, B or Start closes.
        menu = keys[keys.index('if (menu != null) {'):keys.index('if (list != null) {')]
        self.assertIn('if (!down) hideMenu();', menu)
        # Since 0.12.10 the last row is "Controls": left and right do nothing on it, A opens the screen.
        self.assertIn('if (down && menuRow < VisualiserPresets.SETTING_NAMES.length) { change(menuRow, code == KeyEvent.KEYCODE_DPAD_LEFT ? -1 : 1); markMenu(); }', menu)
        self.assertIn('if (menuRow >= VisualiserPresets.SETTING_NAMES.length) { if (!down) showControls(); }\n                else if (first) { change(menuRow, 1); markMenu(); }', menu)
        # In "Crashed" A gives another try; X asks first and deletes the file only on a second X.
        self.assertIn('if (code == KeyEvent.KEYCODE_BUTTON_X) delete(row.preset, "X");', keys)
        # Since 0.12.10 (his yes, 2026-12-26) "Hidden" deletes too, on Y, asked first in the same way; any other
        # button still takes the question back.
        self.assertIn('boolean inHidden = list != null && VisualiserPresets.HIDDEN_FOLDER.equals(listFolder);', keys)
        self.assertIn('if (first && code != (inHidden ? KeyEvent.KEYCODE_BUTTON_Y : KeyEvent.KEYCODE_BUTTON_X)) deleteAsked = null;', keys)
        self.assertIn('} else if (inHidden && code == KeyEvent.KEYCODE_BUTTON_Y) {', keys)
        self.assertIn('delete(row.preset, "Y");', keys)
        self.assertEqual(window.count('delete(row.preset, '), 2)
        delete = window[window.index('private void delete(int index, String button)'):window.index('/** Y: the preset joins')]
        self.assertIn('say("Delete this preset? " + button + " again deletes the file.\\n" + title, DELETE_ASK_MS);', delete)
        self.assertLess(delete.index('if (!VisualiserPresets.writable(context, folder)) {'), delete.index('if (!place.equals(deleteAsked)) {'))
        self.assertLess(delete.index('if (!place.equals(deleteAsked)) {'), delete.index('VisualiserPresets.delete(context, tree, entry)'))
        asked = delete[delete.index('if (!place.equals(deleteAsked)) {'):delete.index('deleteAsked = null;')]
        self.assertIn('return;', asked)
        self.assertEqual(window.count('VisualiserPresets.delete('), 1)  # Nowhere else is a file deleted.
        self.assertIn('if (VisualiserPresets.CRASHED_FOLDER.equals(listFolder)) {\n            tryAgain(row.preset);', window)
        # The volume keys and anything else not named stay Android's.
        self.assertIn('default:\n                return false;', keys)
        self.assertNotIn('KEYCODE_VOLUME', keys)
        self.assertIn('@Override public boolean onSingleTapUp(MotionEvent event) { close(true); return true; }', window)
        self.assertIn('@Override public void onLongPress(MotionEvent event) { showList(); }', window)
        # A second "down" hides the usage panel, and nothing reads while it is hidden.
        usage = window[window.index('private void toggleUsage()'):window.index('private static Integer gpuBusy()')]
        self.assertLess(usage.index('handler.removeCallbacks(showUsage);'), usage.index('usage = null;'))
        self.assertIn('if (!shown || usage == null) return;', window)
        # No new root call for the readings: the temperatures come with the sound from the helper that runs anyway.
        self.assertNotIn('RootClient', window)
        self.assertIn('if (hops++ % HEAT_EVERY == 0) write(out, heat());', (JAVA / 'EchoTap.java').read_text())
        # Notes are in the theme's colour, in the app's pixel box.
        self.assertIn('note = Ui.label(context, "", 14, Ui.ACCENT);\n        note.setBackground(new Ui.PixelBox(', window)
        # Auto change never moves on while the browser is open.
        auto = window[window.index('private final Runnable autoChange'):window.index('// The drawing thread')]
        self.assertIn('if (!covered()) {', auto)
        self.assertIn('private boolean covered() { return list != null || menu != null || help != null; }', window)
        self.assertIn('handler.postDelayed(this, autoSeconds * 1000L);', auto)

    def test_settings_sleep_timer_and_the_button_map(self):
        window = (JAVA / 'Visualiser.java').read_text()
        # A changed setting is stored and in effect at once, on the drawing thread where the engine is.
        change = window[window.index('private void change(int setting, int by)'):window.index('private void awake()')]
        self.assertIn('putInt(VisualiserPresets.SETTING_KEYS[setting], value)', change)
        self.assertIn('if (engine != 0) VisualiserEngine.tune(engine, pictures, beat, blend);\n            look();', change)
        # The app's own controls, each in effect at once: a slider, a switch or a segmented choice.
        menu = window[window.index('private void showMenu()'):window.index('private void hideMenu()')]
        # Since 0.12.10 both menus' titles are bigger (his word, 2026-12-26).
        self.assertIn('Ui.title(context, "Visualisation Settings", TITLE_SIZE)', menu)
        self.assertIn('static final int TITLE_SIZE = 20;', window)
        for control in ('new Segmented(context, VisualiserPresets.SETTING_LABELS[setting])', 'Ui.slider(context, VisualiserPresets.sliderSteps(setting), false)',
                        'Ui.toggle(context, "")'):
            self.assertIn(control, menu)
        self.assertIn('set(setting, value);', menu)
        # Change on beats: only the engine's own request on a beat, taken up on the main thread, never while a menu is open.
        self.assertIn('if (cutTenths > 0 && VisualiserEngine.cut(engine)) handler.post(beatChange);', window)
        self.assertIn('if (!shown || covered() || cutTenths == 0) return;', window)
        glue = (ROOT / 'tools/native/visualiser.c').read_text()
        self.assertIn('projectm_set_preset_locked(ENGINE(handle), !cuts);', glue)
        self.assertIn('if (is_hard_cut) cut_asked = 1;', glue)
        self.assertIn('surface.getHolder().setFixedSize(surface.getWidth() / scaleDown, surface.getHeight() / scaleDown);', change)
        # The sleep timer closes without giving the panel back, and every button or touch starts it again.
        self.assertIn('private final Runnable sleep = () -> close(false);', window)
        self.assertIn('if (shown && sleepMinutes > 0) handler.postDelayed(sleep, sleepMinutes * 60000L);', window)
        self.assertIn('if (down) awake();', window)
        self.assertIn('root.setOnTouchListener((view, event) -> { awake(); gestures.onTouchEvent(event); return true; });', window)
        # The button map shows once.
        opening = window[window.index('boolean open()'):window.index('private void readSettings')]
        self.assertIn('if (!preferences.getBoolean(VisualiserPresets.HINT_SEEN, false)) {', opening)
        self.assertEqual(window.count('say(HINT'), 1)
        # With the blend off a preset comes at once.
        self.assertIn('final boolean soft = smooth && blendTenths > 0 && !cut;', window)
        self.assertIn('VisualiserEngine.preset(engine, text, soft);', window)
        # Hidden presets are passed over like the skipped ones.
        self.assertIn('blocked = new java.util.HashSet<>(skipped);\n        blocked.addAll(hidden);', window)
        self.assertNotIn('allowed(presets, skipped,', window)
        # His word 2026-12-25: choosing a folder keeps the favourites, the hidden and the crashed lists.
        folder = (JAVA / 'MainActivity.java').read_text()
        folder = folder[folder.index('private void finishVisualiserFolder('):folder.index('private void importPresets()')]
        for kept in ('FAVOURITES', 'HIDDEN', 'SKIPPED'):
            self.assertNotIn('VisualiserPresets.' + kept, folder)
        self.assertIn('.remove(VisualiserPresets.LAST).remove(VisualiserPresets.LOADING).apply();', folder)

    def test_controls_are_in_sight_in_both_menus_and_on_their_own_screen(self):
        window = (JAVA / 'Visualiser.java').read_text()
        self.assertIn('static final String BROWSER_TITLE = "Preset Browser";', window)
        self.assertIn('listTitle = Ui.title(context, "", TITLE_SIZE);', window)
        browse = window[window.index('private void browse(String folder, String cameFrom)'):window.index('private VisualiserPresets.Row selectedRow()')]
        self.assertIn('listTitle.setText(folder.isEmpty() ? BROWSER_TITLE : "< " + VisualiserPresets.folderTitle(folder));', browse)
        # The box under the list says what works in the folder that shows.
        self.assertIn('fillControls(listControls, VisualiserPresets.HIDDEN_FOLDER.equals(folder) ? "Controls · Hidden"', browse)
        self.assertIn('browserControls(folder)', browse)
        self.assertIn('{"X", "Show again (unhide)"}', window)
        self.assertIn('{"Y", "Delete the file (asks first)"}, {"B", "Back"}};', window)
        self.assertIn('static final String[][] CRASHED_CONTROLS = {{"A", "Try again"}, {"X", "Delete the file (asks first)"}, {"B", "Back"}};', window)
        # What the boxes say is what the buttons do: unhide is X in "Hidden", as hide() toggles.
        self.assertIn('boolean added = hidden.add(place);\n        if (!added) hidden.remove(place);', window)
        # "Visualisation Settings": its own box, and a last row "Controls" that opens the screen with every button.
        menu = window[window.index('private void showMenu()'):window.index('private void hideMenu()')]
        self.assertIn('fillControls(menuBox, "Controls", SETTINGS_CONTROLS);', menu)
        self.assertIn('menuNames[count] = Ui.label(context, "Controls", 14, Ui.TEXT);', menu)
        self.assertIn('controlsButton.setOnClickListener(view -> showControls());', menu)
        self.assertNotIn('Up / down: setting · Left / right or A: change', window)
        mark = window[window.index('private void markMenu()'):window.index('private void hideMenu()')]
        self.assertIn('if (setting >= VisualiserPresets.SETTING_NAMES.length) continue;', mark)
        screen = window[window.index('private void showControls()'):window.index('private void hideControls()')]
        self.assertIn('{PICTURE_CONTROLS, TOUCH_CONTROLS, BROWSER_CONTROLS, HIDDEN_CONTROLS, CRASHED_CONTROLS, SETTINGS_CONTROLS}', screen)
        self.assertIn('Ui.title(context, "Controls", TITLE_SIZE)', screen)
        # It takes the buttons while it shows, and closing it gives the settings back.
        keys = window[window.index('private boolean key(KeyEvent event)'):window.index('private void showList()')]
        self.assertLess(keys.index('if (help != null) {'), keys.index('if (menu != null) {'))
        self.assertIn('if (!down) hideControls();', keys[keys.index('if (help != null) {'):keys.index('if (menu != null) {')])
        hide = window[window.index('private void hideControls()'):window.index('private View help;')]
        self.assertIn('showMenu();', hide)
        # No controls box on the picture itself (his word): the hint there still shows only once.
        opening = window[window.index('boolean open()'):window.index('private void readSettings')]
        self.assertNotIn('controlsBox', opening)
        # The picture's own buttons, as the screen lists them, are the ones the code reads.
        for button, does in (('"▲", "Random preset"', 'random()'), ('"▼", "Usage panel on / off"', 'toggleUsage()'),
                             ('"A", "Auto change on / off"', 'toggleAuto()'), ('"Y", "Favourite on / off"', 'star(current)'),
                             ('"X", "Hide the preset"', 'hide(current)')):
            self.assertIn('{' + button + '}', window)
            self.assertIn(does, keys)

    def test_it_starts_with_the_preset_used_last_from_a_kept_copy(self):
        window = (JAVA / 'Visualiser.java').read_text()
        presets = (JAVA / 'VisualiserPresets.java').read_text()
        # Every preset that was read is kept, by its place in the folder.
        show = window[window.index('private void show(int index'):window.index('private void random()')]
        self.assertIn('if (read != null) VisualiserPresets.keep(context, entry.path(), read);', show)
        read = window[window.index('private void readFolder()'):window.index('private String startedWith;')]
        # The kept copy goes to the engine before the folder is read, only when it is the preset stored as last
        # and not a hidden or crashed one, and under the same crash mark as any preset.
        self.assertLess(read.index('VisualiserPresets.kept(context)'), read.index('VisualiserPresets.read(context, tree)'))
        self.assertIn('if (kept == null || !kept[0].equals(last)) return;', read)
        self.assertIn('if (!shown || current >= 0 || blocked.contains(kept[0])) return;', read)
        self.assertLess(read.index('putString(VisualiserPresets.LOADING, kept[0]).commit();'), read.index('VisualiserEngine.preset(engine, text, false)'))
        self.assertIn('final String text = borders ? kept[1] : VisualiserPresets.noBorders(kept[1]);', read)
        # Once the folder is read, the same preset is not loaded a second time; another one still is.
        self.assertIn('else if (current < 0 && presets.get(index).path().equals(startedWith)) current = index;', read)
        self.assertIn('else if (current < 0) show(index, false, false);', read)
        # The copy is the app's own file, written whole and renamed; an odd one is not read back.
        keep = presets[presets.index('static void keep(Context context, String place, String text) {'):presets.index('static String[] kept(Context context) {')]
        self.assertIn('new java.io.File(context.getFilesDir(), KEPT)', keep)
        self.assertIn('if (!next.renameTo(file)) next.delete();', keep)
        parts = presets[presets.index('static String[] keptParts(String whole) {'):presets.index('static String text(Context context, Uri tree, Entry entry) {')]
        self.assertIn('if (line <= 0 || line == whole.length() - 1) return null;', parts)
        self.assertIn('if (!file.isFile() || file.length() > 4L * KEPT_MOST) return null;', presets)

    def test_a_preset_that_took_the_engine_down_is_skipped(self):
        window = (JAVA / 'Visualiser.java').read_text()
        # Marked, written through, before the engine gets the preset.
        show = window[window.index('private void show(int index'):window.index('private void random()')]
        self.assertLess(show.index('putString(VisualiserPresets.LOADING, entry.path()).commit();'),
                        show.index('VisualiserEngine.preset(engine, text, soft)'))
        # The mark goes after some good pictures, and when it is closed with the engine up.
        self.assertIn('if (goodLeft > 0 && --goodLeft == 0) handler.post(this::loaded);', window)
        close = window[window.index('void close(boolean back)'):]
        self.assertLess(close.index('loaded();'), close.index('VisualiserEngine.destroy(engine)'))
        # Found at the next opening, it joins the skipped ones.
        opening = window[window.index('boolean open()'):window.index('root = new FrameLayout')]
        self.assertIn('skipped.add(unfinished);', opening)
        self.assertIn('.remove(VisualiserPresets.LOADING)', opening)
        # They show in "Crashed", where one gets another try: it leaves the list before the engine gets it again.
        again = window[window.index('private void tryAgain(int index)'):window.index('private void delete(int index, String button)')]
        self.assertLess(again.index('skipped.remove(place);'), again.index('show(index, true, true);'))
        self.assertIn('VisualiserPresets.rows(presets, folder, favourites, hidden, skipped)', window)

    def test_presets_come_only_from_the_chosen_folder(self):
        presets = (JAVA / 'VisualiserPresets.java').read_text()
        self.assertIn('DocumentsContract.buildChildDocumentsUriUsingTree(tree', presets)
        self.assertNotIn('Environment.getExternalStorage', presets)
        manifest = (ROOT / 'app/src/main/AndroidManifest.xml').read_text()
        for permission in ('READ_EXTERNAL_STORAGE', 'MANAGE_EXTERNAL_STORAGE', 'READ_MEDIA'):
            self.assertNotIn(permission, manifest)
        activity = (JAVA / 'MainActivity.java').read_text()
        self.assertIn('new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE), VISUALISER_FOLDER', activity)
        self.assertIn('takePersistableUriPermission(chosen, Intent.FLAG_GRANT_READ_URI_PERMISSION)', activity)
        # Since 0.12.5 the folder is kept writable too, for the one thing the user asks by hand: deleting a crashed preset.
        self.assertIn('takePersistableUriPermission(chosen, Intent.FLAG_GRANT_WRITE_URI_PERMISSION)', activity)
        self.assertEqual(presets.count('DocumentsContract.deleteDocument('), 1)
        for other in ('createDocument', 'renameDocument', 'moveDocument', 'openOutputStream'):
            self.assertNotIn(other, presets)
        self.assertIn('Ui.button(this, "Visualiser presets folder", Ui.BUTTON_TONAL)', activity)
        # No preset is part of the app.
        self.assertEqual([path.name for path in (ROOT / 'app/src/main/assets').rglob('*.milk')], [])

    def test_the_button_is_offered_only_on_the_trial_device_with_the_helper(self):
        service = (JAVA / 'RouteOverlayService.java').read_text()
        offer = service[service.index('getBoolean(VisualiserEngine.TRIAL, false)) {'):]
        offer = offer[:offer.index('\n        }\n')]
        self.assertIn('Spectrum.checkAvailable(overlayContext', offer)
        self.assertIn('if (available && eqPanel == asked && !stopped) asked.offerVisualiser(this::openVisualiser);', offer)
        self.assertNotIn('Build.DEVICE', service[service.index('private void openEqPanel()'):])
        panel = (JAVA / 'OverlayEq.java').read_text()
        self.assertIn('visualiserChip.setVisibility(visualiserOpener != null ? View.VISIBLE : View.GONE);', panel)
        self.assertIn('Ui.chip(context, "Visualiser")', panel)
        # The app stores what the backend said the device is; the card shows by the same answer.
        activity = (JAVA / 'MainActivity.java').read_text()
        self.assertIn('boolean visualiser = VisualiserEngine.onTrial(status.get("device_profile"));', activity)
        self.assertIn('visualiserCard.setVisibility(visualiser ? View.VISIBLE : View.GONE);', activity)
        # A service started only for the panel stays while the visualiser is shown.
        opening = service[service.index('private void openVisualiser() {'):service.index('private void closeEqPanel() {')]
        self.assertIn('panelOnly = false;\n        closeEqPanel();\n        panelOnly = only;', opening)
        # Closed by the user it gives the panel back; closed with the screen it does not.
        # Opened from the panel, that is; opened alone by the user's own buttons it closes to the game.
        self.assertIn('private void openVisualiser() { openVisualiser(false); }', opening)
        self.assertIn('if (back && !alone) openEqPanel();\n            if (cover == null && panelOnly && tile == null) stopSelf();', opening)
        # A panel asked for while it shows takes its place, and the service stays for it.
        panel_open = service[service.index('private void openEqPanel() {'):]
        self.assertIn('panelFollows = true;\n            visualiser.close(false);\n            panelFollows = false;', panel_open)
        self.assertIn('if (stopped || panelFollows) return;', opening)

    def test_the_users_own_buttons_open_it_and_take_no_key(self):
        bar = (JAVA / 'VolumeBarService.java').read_text()
        watch = bar[bar.index('private void watchShortcut(KeyEvent event, int key) {'):bar.index('/** One step without Android')]
        # It only looks: it returns nothing, so onKeyEvent's answer for a controller button is what it was.
        self.assertNotIn('return true', watch)
        self.assertNotIn('return false', watch)
        key = bar.split('protected boolean onKeyEvent(KeyEvent event) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertEqual(key.count('watchShortcut(event, key);'), 1)
        # Nothing without the trial on this device, without buttons of the user's own, or while the app asks for them.
        self.assertLess(watch.index('if (shortcutDone || VisualiserShortcut.capturing) return;'), watch.index('startForegroundService('))
        self.assertLess(watch.index('if (!preferences.getBoolean(VisualiserEngine.TRIAL, false)) return;'), watch.index('startForegroundService('))
        self.assertLess(watch.index('VisualiserShortcut.complete(padHeld, VisualiserShortcut.parse('), watch.index('startForegroundService('))
        self.assertIn('if (!VisualiserShortcut.allowed(key)) return;', watch)
        self.assertIn('.setAction(RouteOverlayService.OPEN_VISUALISER)', watch)
        # The overlay service checks the trial and the sound helper again, and ends when it was started for this alone.
        service = (JAVA / 'RouteOverlayService.java').read_text()
        start = service[service.index('if (intent != null && OPEN_VISUALISER.equals(intent.getAction())) {'):service.index('if (panelOnly) {\n            // The tile was asked for')]
        self.assertLess(service.index('!Settings.canDrawOverlays(this)'), service.index('OPEN_VISUALISER.equals(intent.getAction())'))
        self.assertIn('if (visualiser != null || opening) return START_NOT_STICKY;', start)
        self.assertIn('if (!trial) {', start)
        self.assertIn('Spectrum.checkAvailable(overlayContext', start)
        self.assertIn('if (available && visualiser == null) openVisualiser(cover == null);', start)
        self.assertIn('if (visualiser == null && cover == null && panelOnly && tile == null) stopSelf();', start)
        # The app asks for the buttons itself, and while it does a press opens nothing.
        activity = (JAVA / 'MainActivity.java').read_text()
        ask = activity[activity.index('private void askVisualiserShortcut() {'):activity.index('private void saveVisualiserShortcut(')]
        self.assertIn('VisualiserShortcut.capturing = true;', ask)
        self.assertIn('dialog.setOnDismissListener(shown -> VisualiserShortcut.capturing = false);', ask)
        self.assertIn('Ui.button(this, "Visualiser button combination", Ui.BUTTON_TONAL)', activity)
        manifest = (ROOT / 'app/src/main/AndroidManifest.xml').read_text()
        self.assertEqual(manifest.count('android.permission.BIND_ACCESSIBILITY_SERVICE'), 1)  # No second service for it.

    def test_the_engine_is_its_own_library_and_both_belong_to_their_sources(self):
        record = dict(reversed(line.split('  ', 1)) for line in (LIBS / 'libayavis.source.sha256').read_text().splitlines())
        digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertEqual(record['tools/native/visualiser.c'], digest(ROOT / 'tools/native/visualiser.c'))
        self.assertEqual(record['libprojectM-4.so'], digest(LIBS / 'libprojectM-4.so'))
        self.assertEqual(record['libayavis.so'], digest(LIBS / 'libayavis.so'))
        tool = (ROOT / 'tools/build_visualiser.py').read_text()
        commit = re.search(r"PROJECTM_TAG, PROJECTM_COMMIT = '(v[0-9.]+)', '([0-9a-f]{40})'", tool)
        self.assertEqual(record['projectm ' + commit.group(1)], commit.group(2))
        # The app's layer only calls the engine: it links to it and carries none of it.
        layer = (LIBS / 'libayavis.so').read_bytes()
        self.assertIn(b'libprojectM-4.so', layer)
        self.assertLess(len(layer), 20000)
        engine = (LIBS / 'libprojectM-4.so').read_bytes()
        self.assertEqual(set(re.findall(rb'lib[A-Za-z0-9_+-]+\.so', engine)) - {b'libprojectM-4.so'},
                         {b'libGLESv3.so', b'libdl.so', b'libm.so', b'libc.so'})
        self.assertNotIn(b'Java_dev_dmgaudio', engine)

    @unittest.skipUnless(APK.is_file(), 'Build the APK first')
    def test_the_built_apk_carries_both_libraries(self):
        with zipfile.ZipFile(APK) as apk:
            for name in ('libprojectM-4.so', 'libayavis.so'):
                self.assertEqual(apk.read('lib/arm64-v8a/' + name), (LIBS / name).read_bytes())


if __name__ == '__main__':
    unittest.main()
