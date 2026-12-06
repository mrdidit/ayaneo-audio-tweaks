/* Generated verbatim from current tools/native/system_eq.c; offline build only. */
static int support_guard(void){
 if(getuid()!=0 || !property_is("ro.build.display.id","01.00_20250708_private_user"))return 0;
 u32 candidate=property_is("ro.product.model","Pocket EVO") && property_is("ro.product.device.type","AR07")?EQ_DEVICE_EVO0708:property_is("ro.product.model","Pocket DMG") && property_is("ro.product.device.type","AR02")?EQ_DEVICE_DMG0708:EQ_DEVICE_UNSELECTED;
 if(!select_eq_device(candidate))return 0;
 static const char *commands[]={"/system/bin/sha256sum /vendor/lib64/libagmclient.so","/system/bin/sha256sum /vendor/lib64/libagm.so","/system/bin/sha256sum /vendor/lib64/libar-gsl.so","/system/bin/sha256sum /vendor/lib64/vendor.qti.hardware.AGMIPC@1.0-impl.so"};
 static const char *hashes[]={"211cf2758d648ad2477c3bddc805f89a7e31db9c4c691a60d2cac0bb3bb8d1cb","e66438ef0743582700cf82a6d9feea9b69f715655c672a5b54f069ea89080374","04ff78634b6c8b20a1284265638d046a03935fb7e63fa882370634f7ce686611","00fd59b33a3027e6be2752df3cab4acea3d3df112e5e0dfed4e618cacdf88cba"};char actual[65];
 for(int i=0;i<4;i++)if(!file_hash(commands[i],actual) || strcmp(actual,hashes[i]))return 0;
 const char *const *acdb_hashes=eq_device==EQ_DEVICE_EVO0708?dmg_eq_supported_acdb_sha256:dmg0708_eq_supported_acdb_sha256;
 u32 acdb_count=eq_device==EQ_DEVICE_EVO0708?DMG_EQ_ACDB_HASH_COUNT:DMG0708_EQ_ACDB_HASH_COUNT;
 if(!file_hash("/system/bin/sha256sum /vendor/etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb",actual))return 0;for(u32 i=0;i<acdb_count;i++)if(!strcmp(actual,acdb_hashes[i]))return 1;return 0;
}
