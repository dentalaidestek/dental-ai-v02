const {test}=require('node:test');
const assert=require('node:assert/strict');
const config=require('../app.json').expo;

test('voice examination APK requests Android microphone permission',()=>{
 assert.equal(config.android.blockedPermissions.includes('android.permission.RECORD_AUDIO'),false);
 const plugin=config.plugins.find(item=>Array.isArray(item)&&item[0]==='expo-audio');
 assert.ok(plugin,'expo-audio config plugin must be configured');
 assert.equal(plugin[1].recordAudioAndroid,true);
 assert.equal(typeof plugin[1].microphonePermission,'string');
 assert.ok(plugin[1].microphonePermission.length>0);
});

test('clinical voice recording permission has a clear iOS usage explanation',()=>{
 const plugin=config.plugins.find(item=>Array.isArray(item)&&item[0]==='expo-audio');
 assert.notEqual(plugin[1].microphonePermission,false);
});

test('no config plugin silently blocks the packaged microphone permission',()=>{
 const picker=config.plugins.find(item=>Array.isArray(item)&&item[0]==='expo-image-picker');
 assert.ok(picker,'expo-image-picker config plugin must be configured');
 // microphonePermission:false girdisi expo-image-picker plugin'inde RECORD_AUDIO'yu
 // blockedPermissions'a yaziyor (tools:node="remove"); gradle merger izni paketlenen
 // APK'dan siliyor. v4-v7 APK'larinda mikrofon izni bu tuzak yuzunden yoktu.
 assert.notEqual(picker[1].microphonePermission,false);
 assert.equal(typeof picker[1].microphonePermission,'string');
 assert.ok(picker[1].microphonePermission.length>0);
 assert.equal(config.android.blockedPermissions.includes('android.permission.RECORD_AUDIO'),false);
});
