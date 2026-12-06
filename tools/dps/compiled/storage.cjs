// Generated from src/utils/storage.js; see scripts/compile-rules.cjs.
"use strict";

Object.defineProperty(exports, "__esModule", {
  value: true
});
exports.StorageManager = void 0;
var _defaultBuildContent = require("./defaultBuildContent.js");
var _customAvatarStore = require("./customAvatarStore.js");
var _buildFormat = require("./buildFormat.js");
var _traveler = require("./traveler.js");
var _travelerStorage = require("./travelerStorage.js");
/**
 * 角色 Build 存储管理器（V4）
 *
 * - default/custom 为全局配置
 * - enka 按 UID 隔离，并分别保存只读 enkaBuild 与计算用 aggregateBuild
 * - activeBuildId 按 UID（或无 UID 的全局上下文）保存
 */

var STORAGE_KEY = 'GENSHIN_CALC_DATA';
var ACTIVE_UID_KEY = 'CURRENT_ACTIVE_UID';
var LEGACY_LOCAL_DRAFT_UID = '__local_build_uid__';
var GLOBAL_CONTEXT_KEY = '__global__';
var STORAGE_SCHEMA_VERSION = 4;
var BUILD_STORAGE_UPDATED_EVENT = 'BUILD_STORAGE_UPDATED';
function createEmptyStorage() {
  return {
    schemaVersion: STORAGE_SCHEMA_VERSION,
    globalCharacters: {},
    enkaUsers: {},
    activeBuildByContext: {},
    lastGlobalModifiedAt: 0
  };
}
function isObject(value) {
  return !!value && typeof value === 'object' && !Array.isArray(value);
}
function emitBuildStorageUpdated(uid, avatarId, extra = {}) {
  var normalizedAvatarId = String(avatarId || '').trim();
  if (!normalizedAvatarId) return;
  uni.$emit(BUILD_STORAGE_UPDATED_EVENT, {
    uid: String(uid || ''),
    avatarId: normalizedAvatarId,
    ...extra
  });
}
var StorageManager = exports.StorageManager = {
  _currentUid: (() => {
    var stored = String(uni.getStorageSync(ACTIVE_UID_KEY) || '').trim();
    return stored && stored !== LEGACY_LOCAL_DRAFT_UID ? stored : null;
  })(),
  setCurrentUid(uid) {
    var normalizedUid = String(uid || '').trim();
    this._currentUid = normalizedUid && normalizedUid !== LEGACY_LOCAL_DRAFT_UID ? normalizedUid : null;
    if (this._currentUid) {
      uni.setStorageSync(ACTIVE_UID_KEY, this._currentUid);
    } else {
      uni.removeStorageSync(ACTIVE_UID_KEY);
    }
  },
  getCurrentUid() {
    return this._currentUid;
  },
  _deepClone(value) {
    if (value === undefined || value === null) return value;
    return JSON.parse(JSON.stringify(value));
  },
  _normalizeV4(data) {
    var safeData = isObject(data) ? data : createEmptyStorage();
    safeData.schemaVersion = STORAGE_SCHEMA_VERSION;
    if (!isObject(safeData.globalCharacters)) safeData.globalCharacters = {};
    if (!isObject(safeData.enkaUsers)) safeData.enkaUsers = {};
    if (!isObject(safeData.activeBuildByContext)) safeData.activeBuildByContext = {};
    if (!Number.isFinite(Number(safeData.lastGlobalModifiedAt))) safeData.lastGlobalModifiedAt = 0;
    (0, _travelerStorage.normalizeTravelerStorage)(safeData);
    Object.keys(safeData.globalCharacters).forEach(avatarId => {
      var character = safeData.globalCharacters[avatarId];
      if (!isObject(character)) return;
      if (!isObject(character.builds)) character.builds = {};
      Object.keys(character.builds).forEach(buildId => {
        var record = character.builds[buildId];
        if (!isObject(record)) return;
        record.content = (0, _buildFormat.projectAggregateBuild)(record.content || {}, {
          source: record.content && record.content.__buildSource
        });
        if (!record.content.avatarId) record.content.avatarId = avatarId;
      });
    });
    Object.keys(safeData.enkaUsers).forEach(uid => {
      var user = safeData.enkaUsers[uid];
      if (!isObject(user)) return;
      if (!isObject(user.characters)) user.characters = {};
      Object.keys(user.characters).forEach(avatarId => {
        var record = user.characters[avatarId];
        if (!isObject(record)) return;
        var legacyContent = isObject(record.content) ? record.content : {};
        var enkaBuild = isObject(record.enkaBuild) ? record.enkaBuild : isObject(record.rawBuild) ? record.rawBuild : legacyContent;
        var aggregateSource = isObject(record.aggregateBuild) ? record.aggregateBuild : legacyContent.avatarId ? legacyContent : enkaBuild;
        record.enkaBuild = this._deepClone(enkaBuild || {});
        record.aggregateBuild = (0, _buildFormat.projectAggregateBuild)(aggregateSource || {}, {
          source: 'enka'
        });
        if (!record.enkaBuild.avatarId) record.enkaBuild.avatarId = avatarId;
        if (!record.aggregateBuild.avatarId) record.aggregateBuild.avatarId = avatarId;
        delete record.content;
        delete record.rawBuild;
      });
    });
    return safeData;
  },
  _migrateV3Data(v3Data) {
    var source = isObject(v3Data) ? this._deepClone(v3Data) : {};
    var nextData = createEmptyStorage();
    nextData.globalCharacters = isObject(source.globalCharacters) ? source.globalCharacters : {};
    nextData.enkaUsers = isObject(source.enkaUsers) ? source.enkaUsers : {};
    nextData.activeBuildByContext = isObject(source.activeBuildByContext) ? source.activeBuildByContext : {};
    nextData.lastGlobalModifiedAt = Number(source.lastGlobalModifiedAt || 0);
    return this._normalizeV4(nextData);
  },
  _isLegacyEnkaBuild(buildId, buildRecord) {
    var content = isObject(buildRecord && buildRecord.content) ? buildRecord.content : {};
    var source = String(content.__buildSource || '').trim().toLowerCase();
    var name = String(buildRecord && buildRecord.name || '').trim();
    return buildId === 'default' && (source === 'enka' || name === '同步数据');
  },
  _buildRecordsEqual(left, right) {
    try {
      return JSON.stringify(left || null) === JSON.stringify(right || null);
    } catch (error) {
      return false;
    }
  },
  _resolveMigratedCustomId(globalBuilds, requestedId, uid, buildRecord) {
    var baseId = String(requestedId || '').trim() || `custom_${Date.now()}`;
    if (!globalBuilds[baseId] || this._buildRecordsEqual(globalBuilds[baseId], buildRecord)) {
      return baseId;
    }
    var uidSuffix = String(uid || 'legacy').replace(/[^a-zA-Z0-9_]/g, '_');
    var candidate = `${baseId}_${uidSuffix}`;
    var index = 2;
    while (globalBuilds[candidate] && !this._buildRecordsEqual(globalBuilds[candidate], buildRecord)) {
      candidate = `${baseId}_${uidSuffix}_${index}`;
      index += 1;
    }
    return candidate;
  },
  _migrateLegacyData(legacyData) {
    var nextData = createEmptyStorage();
    var source = isObject(legacyData) ? legacyData : {};
    Object.keys(source).forEach(legacyUid => {
      var userData = isObject(source[legacyUid]) ? source[legacyUid] : {};
      var characters = isObject(userData.characters) ? userData.characters : {};
      var isGlobalContext = legacyUid === LEGACY_LOCAL_DRAFT_UID;
      var contextKey = isGlobalContext ? GLOBAL_CONTEXT_KEY : String(legacyUid);
      if (!isGlobalContext) {
        nextData.enkaUsers[contextKey] = {
          uid: contextKey,
          nickname: String(userData.nickname || ''),
          lastUpdate: Number(userData.lastUpdate || 0),
          lastEnkaSyncAt: Number(userData.lastUpdate || 0),
          characters: {}
        };
      }
      if (!isObject(nextData.activeBuildByContext[contextKey])) {
        nextData.activeBuildByContext[contextKey] = {};
      }
      Object.keys(characters).forEach(rawAvatarId => {
        var avatarId = String(rawAvatarId || '').trim();
        if (!avatarId) return;
        var legacyCharacter = isObject(characters[rawAvatarId]) ? characters[rawAvatarId] : {};
        var legacyBuilds = isObject(legacyCharacter.builds) ? legacyCharacter.builds : {};
        var migratedIdMap = {};
        Object.keys(legacyBuilds).forEach(legacyBuildId => {
          var sourceRecord = isObject(legacyBuilds[legacyBuildId]) ? this._deepClone(legacyBuilds[legacyBuildId]) : null;
          if (!sourceRecord) return;
          if (!isGlobalContext && this._isLegacyEnkaBuild(legacyBuildId, sourceRecord)) {
            nextData.enkaUsers[contextKey].characters[avatarId] = {
              avatarId,
              type: 'enka',
              name: 'Enka 同步',
              updateTime: Number(sourceRecord.updateTime || userData.lastUpdate || 0),
              content: this._deepClone(sourceRecord.content || {})
            };
            migratedIdMap[legacyBuildId] = 'enka';
            return;
          }
          if (legacyBuildId === 'default') {
            var _globalBuilds = this._ensureGlobalCharacter(nextData, avatarId).builds;
            sourceRecord.type = 'default';
            sourceRecord.name = String(sourceRecord.name || '系统推荐');
            if (!_globalBuilds.default || Number(sourceRecord.updateTime || 0) > Number(_globalBuilds.default.updateTime || 0)) {
              _globalBuilds.default = sourceRecord;
            }
            migratedIdMap[legacyBuildId] = 'default';
            return;
          }
          sourceRecord.type = 'custom';
          var globalBuilds = this._ensureGlobalCharacter(nextData, avatarId).builds;
          var migratedId = this._resolveMigratedCustomId(globalBuilds, legacyBuildId, contextKey, sourceRecord);
          globalBuilds[migratedId] = sourceRecord;
          migratedIdMap[legacyBuildId] = migratedId;
        });
        var legacyActiveId = String(legacyCharacter.activeBuildId || 'default');
        var migratedActiveId = migratedIdMap[legacyActiveId] || (nextData.enkaUsers[contextKey] && nextData.enkaUsers[contextKey].characters[avatarId] ? 'enka' : 'default');
        nextData.activeBuildByContext[contextKey][avatarId] = migratedActiveId;
      });
    });
    Object.keys(nextData.globalCharacters).forEach(avatarId => {
      this._ensureDefaultBuild(nextData, avatarId, false);
    });
    return this._normalizeV4(nextData);
  },
  getAllData() {
    var rawData = uni.getStorageSync(STORAGE_KEY) || {};
    if (Number(rawData.schemaVersion) === STORAGE_SCHEMA_VERSION) {
      var needsTravelerMigration = rawData.travelerIdentityVersion !== 1;
      var normalized = this._normalizeV4(rawData);
      if (needsTravelerMigration) this._saveAllData(normalized);
      return normalized;
    }
    if (Number(rawData.schemaVersion) === 3) {
      var migratedV3 = this._migrateV3Data(rawData);
      this._saveAllData(migratedV3);
      return migratedV3;
    }
    var migrated = this._migrateLegacyData(rawData);
    this._saveAllData(migrated);
    if (this._currentUid === LEGACY_LOCAL_DRAFT_UID) {
      this.setCurrentUid(null);
    }
    return migrated;
  },
  _saveAllData(data) {
    uni.setStorageSync(STORAGE_KEY, this._normalizeV4(data));
  },
  _getContextKey(uid = this._currentUid) {
    var normalizedUid = String(uid || '').trim();
    return normalizedUid && normalizedUid !== LEGACY_LOCAL_DRAFT_UID ? normalizedUid : GLOBAL_CONTEXT_KEY;
  },
  _ensureActiveContext(data, uid = this._currentUid) {
    var contextKey = this._getContextKey(uid);
    if (!isObject(data.activeBuildByContext[contextKey])) {
      data.activeBuildByContext[contextKey] = {};
    }
    return data.activeBuildByContext[contextKey];
  },
  _ensureGlobalCharacter(data, avatarId) {
    if (!isObject(data.globalCharacters[avatarId])) {
      data.globalCharacters[avatarId] = {
        avatarId,
        builds: {}
      };
    }
    if (!isObject(data.globalCharacters[avatarId].builds)) {
      data.globalCharacters[avatarId].builds = {};
    }
    return data.globalCharacters[avatarId];
  },
  _getDefaultBuildContent(avatarId) {
    (0, _defaultBuildContent.clearDefaultBuildContentCacheByAvatarId)(avatarId);
    var content = (0, _defaultBuildContent.getDefaultBuildContentByAvatarId)(avatarId);
    if (!content) {
      var customAvatar = (0, _customAvatarStore.getCustomAvatarById)(avatarId);
      if (customAvatar) {
        content = isObject(customAvatar.defaultBuild) ? this._deepClone(customAvatar.defaultBuild) : (0, _customAvatarStore.buildCustomAvatarDefaultBuild)(customAvatar);
      }
    }
    return content;
  },
  _ensureDefaultBuild(data, avatarId, refresh = false) {
    var character = this._ensureGlobalCharacter(data, avatarId);
    if (character.builds.default && !refresh) return character.builds.default;
    var content = this._getDefaultBuildContent(avatarId);
    if (!isObject(content)) return character.builds.default || null;
    character.builds.default = {
      type: 'default',
      name: '系统推荐',
      updateTime: Date.now(),
      content: this._deepClone(content)
    };
    return character.builds.default;
  },
  _getEnkaBuild(data, uid, avatarId) {
    var normalizedUid = String(uid || '').trim();
    if (!normalizedUid) return null;
    var user = data.enkaUsers[normalizedUid];
    return user && isObject(user.characters) && isObject(user.characters[avatarId]) ? user.characters[avatarId] : null;
  },
  _getGlobalBuild(data, avatarId, buildId) {
    var character = data.globalCharacters[avatarId];
    return character && isObject(character.builds) && isObject(character.builds[buildId]) ? character.builds[buildId] : null;
  },
  _isBuildAvailable(data, uid, avatarId, buildId) {
    if (buildId === 'enka') return !!this._getEnkaBuild(data, uid, avatarId);
    return !!this._getGlobalBuild(data, avatarId, buildId);
  },
  _getRecentCustomBuildId(data, avatarId) {
    var character = data.globalCharacters[avatarId];
    var builds = character && isObject(character.builds) ? character.builds : {};
    return Object.keys(builds).filter(buildId => buildId !== 'default' && builds[buildId] && builds[buildId].type !== 'enka').sort((left, right) => Number(builds[right].updateTime || 0) - Number(builds[left].updateTime || 0))[0] || '';
  },
  _resolveFallbackBuildId(data, uid, avatarId, preferEnka = false) {
    if (preferEnka && this._getEnkaBuild(data, uid, avatarId)) return 'enka';
    var globalActive = data.activeBuildByContext[GLOBAL_CONTEXT_KEY] && data.activeBuildByContext[GLOBAL_CONTEXT_KEY][avatarId];
    if (globalActive && globalActive !== 'enka' && this._isBuildAvailable(data, uid, avatarId, globalActive)) {
      return globalActive;
    }
    if (this._getGlobalBuild(data, avatarId, 'default')) return 'default';
    if (this._getEnkaBuild(data, uid, avatarId)) return 'enka';
    return this._getRecentCustomBuildId(data, avatarId);
  },
  _getActiveBuildId(data, uid, avatarId) {
    var contextKey = this._getContextKey(uid);
    var activeId = data.activeBuildByContext[contextKey] && String(data.activeBuildByContext[contextKey][avatarId] || '').trim();
    if (activeId && this._isBuildAvailable(data, uid, avatarId, activeId)) return activeId;
    return this._resolveFallbackBuildId(data, uid, avatarId, false);
  },
  _getBuildRecord(data, uid, avatarId, buildId) {
    return buildId === 'enka' ? this._getEnkaBuild(data, uid, avatarId) : this._getGlobalBuild(data, avatarId, buildId);
  },
  _getBuildAggregateContent(buildRecord, buildId) {
    if (!isObject(buildRecord)) return null;
    if (buildId === 'enka') {
      return isObject(buildRecord.aggregateBuild) ? buildRecord.aggregateBuild : null;
    }
    return isObject(buildRecord.content) ? buildRecord.content : null;
  },
  getUidList() {
    var data = this.getAllData();
    var globalIds = Object.keys(data.globalCharacters);
    return Object.keys(data.enkaUsers).map(uid => {
      var user = data.enkaUsers[uid] || {};
      var enkaIds = isObject(user.characters) ? Object.keys(user.characters) : [];
      return {
        uid,
        nickname: String(user.nickname || ''),
        lastUpdate: Number(user.lastEnkaSyncAt || user.lastUpdate || 0),
        characterCount: new Set(globalIds.concat(enkaIds)).size,
        enkaCharacterCount: enkaIds.length
      };
    }).sort((left, right) => right.lastUpdate - left.lastUpdate || left.uid.localeCompare(right.uid));
  },
  saveEnkaResult(uid, playerNickname, avatarList) {
    var normalizedUid = String(uid || '').trim();
    if (!/^\d{9,10}$/.test(normalizedUid) || !Array.isArray(avatarList)) {
      throw new Error('INVALID_ENKA_SAVE_INPUT');
    }
    var data = this.getAllData();
    var now = Date.now();
    if (!isObject(data.enkaUsers[normalizedUid])) {
      data.enkaUsers[normalizedUid] = {
        uid: normalizedUid,
        nickname: '',
        lastUpdate: 0,
        lastEnkaSyncAt: 0,
        characters: {}
      };
    }
    var user = data.enkaUsers[normalizedUid];
    if (!isObject(user.characters)) user.characters = {};
    user.nickname = String(playerNickname || '旅行者');
    var activeContext = this._ensureActiveContext(data, normalizedUid);
    var updatedAvatarIds = [];
    avatarList.forEach(newCharacter => {
      var parsedEnkaBuild = isObject(newCharacter && newCharacter.enkaBuild) ? newCharacter.enkaBuild : newCharacter;
      var parsedAggregateBuild = isObject(newCharacter && newCharacter.aggregateBuild) ? newCharacter.aggregateBuild : (0, _buildFormat.projectAggregateBuild)(parsedEnkaBuild || {}, {
        source: 'enka'
      });
      var avatarId = String(newCharacter && newCharacter.avatarId || parsedAggregateBuild && parsedAggregateBuild.avatarId || parsedEnkaBuild && parsedEnkaBuild.avatarId || '').trim();
      if (!avatarId || !isObject(newCharacter)) return;
      user.characters[avatarId] = {
        avatarId,
        type: 'enka',
        name: 'Enka 同步',
        updateTime: now,
        enkaBuild: this._deepClone(parsedEnkaBuild),
        aggregateBuild: (0, _buildFormat.projectAggregateBuild)(parsedAggregateBuild, {
          source: 'enka'
        })
      };
      activeContext[avatarId] = 'enka';
      updatedAvatarIds.push(avatarId);
    });
    user.lastUpdate = now;
    user.lastEnkaSyncAt = now;
    this._saveAllData(data);
    this.setCurrentUid(normalizedUid);
    uni.$emit('ENKA_DATA_UPDATED', {
      uid: normalizedUid,
      avatarIds: updatedAvatarIds.slice()
    });
    return data;
  },
  getStoredAvatarIds(uid = this._currentUid) {
    var data = this.getAllData();
    var globalIds = Object.keys(data.globalCharacters);
    var normalizedUid = String(uid || '').trim();
    var user = normalizedUid ? data.enkaUsers[normalizedUid] : null;
    var enkaIds = user && isObject(user.characters) ? Object.keys(user.characters) : [];
    return Array.from(new Set(globalIds.concat(enkaIds)));
  },
  getEnkaAvatarIds(uid = this._currentUid) {
    var data = this.getAllData();
    var normalizedUid = String(uid || '').trim();
    var user = normalizedUid ? data.enkaUsers[normalizedUid] : null;
    return user && isObject(user.characters) ? Object.keys(user.characters) : [];
  },
  getEnkaBuildSnapshot(uid = this._currentUid) {
    var data = this.getAllData();
    var normalizedUid = String(uid || '').trim();
    var user = normalizedUid ? data.enkaUsers[normalizedUid] : null;
    var characters = user && isObject(user.characters) ? user.characters : {};
    var avatarIds = Object.keys(characters);
    var builds = {};
    avatarIds.forEach(avatarId => {
      var record = characters[avatarId];
      builds[avatarId] = record && isObject(record.enkaBuild) ? this._deepClone(record.enkaBuild) : null;
    });
    return {
      uid: normalizedUid,
      avatarIds,
      builds
    };
  },
  getCharacters(uid = this._currentUid) {
    return this.getStoredAvatarIds(uid).map(avatarId => ({
      avatarId,
      activeBuildId: this.getActiveBuildMeta(avatarId, uid)?.buildId || '',
      builds: this.getAvailableBuilds(avatarId, uid)
    }));
  },
  getAvailableBuilds(charId, uid = this._currentUid) {
    var avatarId = (0, _traveler.normalizeTravelerId)(charId);
    if (!avatarId) return [];
    var data = this.getAllData();
    var activeBuildId = this._getActiveBuildId(data, uid, avatarId);
    var result = [];
    var enkaBuild = this._getEnkaBuild(data, uid, avatarId);
    if (enkaBuild) {
      result.push({
        ...this._deepClone(enkaBuild),
        content: this._deepClone(enkaBuild.aggregateBuild || {}),
        buildId: 'enka',
        type: 'enka',
        isActive: activeBuildId === 'enka'
      });
    }
    var character = data.globalCharacters[avatarId];
    var globalBuilds = character && isObject(character.builds) ? character.builds : {};
    Object.keys(globalBuilds).forEach(buildId => {
      var build = globalBuilds[buildId];
      if (!isObject(build)) return;
      result.push({
        ...this._deepClone(build),
        buildId,
        type: buildId === 'default' ? 'default' : 'custom',
        isActive: activeBuildId === buildId
      });
    });
    return result;
  },
  ensureCharacterWithDefaultBuild(charId) {
    var avatarId = (0, _traveler.normalizeTravelerId)(charId);
    if (!avatarId) return {
      ok: false,
      reason: 'invalid_char_id'
    };
    var data = this.getAllData();
    var existed = !!data.globalCharacters[avatarId];
    var defaultBuild = this._ensureDefaultBuild(data, avatarId, true);
    if (!defaultBuild) return {
      ok: false,
      reason: 'missing_default_build'
    };
    var activeContext = this._ensureActiveContext(data, this._currentUid);
    var currentActive = this._getActiveBuildId(data, this._currentUid, avatarId);
    if (!currentActive) activeContext[avatarId] = 'default';
    data.lastGlobalModifiedAt = Date.now();
    this._saveAllData(data);
    return {
      ok: true,
      created: !existed,
      uid: this._currentUid,
      character: {
        avatarId,
        activeBuildId: this._getActiveBuildId(data, this._currentUid, avatarId),
        builds: this.getAvailableBuilds(avatarId, this._currentUid)
      }
    };
  },
  getActiveBuildContent(charId, uid = this._currentUid) {
    var avatarId = (0, _traveler.normalizeTravelerId)(charId);
    if (!avatarId) return null;
    var data = this.getAllData();
    var activeBuildId = this._getActiveBuildId(data, uid, avatarId);
    var build = activeBuildId ? this._getBuildRecord(data, uid, avatarId, activeBuildId) : null;
    var aggregateContent = this._getBuildAggregateContent(build, activeBuildId);
    if (aggregateContent) return this._deepClone(aggregateContent);
    var fallback = (0, _defaultBuildContent.getDefaultBuildContentByAvatarId)(avatarId);
    return isObject(fallback) ? this._deepClone(fallback) : null;
  },
  getActiveBuildMeta(charId, uid = this._currentUid) {
    var avatarId = (0, _traveler.normalizeTravelerId)(charId);
    if (!avatarId) return null;
    var data = this.getAllData();
    var activeBuildId = this._getActiveBuildId(data, uid, avatarId);
    var build = activeBuildId ? this._getBuildRecord(data, uid, avatarId, activeBuildId) : null;
    var aggregateContent = this._getBuildAggregateContent(build, activeBuildId);
    if (aggregateContent) {
      return {
        buildId: activeBuildId,
        buildName: String(build.name || ''),
        type: activeBuildId === 'enka' ? 'enka' : activeBuildId === 'default' ? 'default' : 'custom',
        isStored: true,
        isFallbackDefault: false,
        source: String(aggregateContent.__buildSource || '')
      };
    }
    var fallback = (0, _defaultBuildContent.getDefaultBuildContentByAvatarId)(avatarId);
    return isObject(fallback) ? {
      buildId: 'default',
      buildName: '系统推荐',
      type: 'default',
      isStored: false,
      isFallbackDefault: true,
      source: String(fallback.__buildSource || '')
    } : null;
  },
  getEnkaBuildContent(charId, uid = this._currentUid) {
    var avatarId = (0, _traveler.normalizeTravelerId)(charId);
    if (!avatarId) return null;
    var data = this.getAllData();
    var build = this._getEnkaBuild(data, uid, avatarId);
    return build && isObject(build.enkaBuild) ? this._deepClone(build.enkaBuild) : null;
  },
  setActiveBuild(charId, buildId, uid = this._currentUid) {
    var avatarId = (0, _traveler.normalizeTravelerId)(charId);
    var normalizedBuildId = String(buildId || '').trim();
    if (!avatarId || !normalizedBuildId) return false;
    var data = this.getAllData();
    if (normalizedBuildId === 'default' && !this._getGlobalBuild(data, avatarId, 'default')) {
      this._ensureDefaultBuild(data, avatarId, false);
    }
    if (!this._isBuildAvailable(data, uid, avatarId, normalizedBuildId)) return false;
    var activeContext = this._ensureActiveContext(data, uid);
    activeContext[avatarId] = normalizedBuildId;
    this._saveAllData(data);
    emitBuildStorageUpdated(uid, avatarId, {
      type: 'set_active_build',
      buildId: normalizedBuildId
    });
    return true;
  },
  _createCustomBuildId(globalBuilds) {
    var baseId = `custom_${Date.now()}`;
    var buildId = baseId;
    var index = 2;
    while (globalBuilds[buildId]) {
      buildId = `${baseId}_${index}`;
      index += 1;
    }
    return buildId;
  },
  saveNewBuild(charId, buildName, charData, uid = this._currentUid) {
    var avatarId = (0, _traveler.normalizeTravelerId)(charId);
    var safeContent = (0, _buildFormat.projectAggregateBuild)(charData, {
      source: charData && charData.__buildSource
    });
    if (!avatarId || !isObject(safeContent)) return null;
    var data = this.getAllData();
    var character = this._ensureGlobalCharacter(data, avatarId);
    this._ensureDefaultBuild(data, avatarId, false);
    var buildId = this._createCustomBuildId(character.builds);
    character.builds[buildId] = {
      type: 'custom',
      name: String(buildName || '自定义方案'),
      updateTime: Date.now(),
      content: safeContent
    };
    this._ensureActiveContext(data, uid)[avatarId] = buildId;
    data.lastGlobalModifiedAt = Date.now();
    this._saveAllData(data);
    emitBuildStorageUpdated(uid, avatarId, {
      type: 'save_new_build',
      buildId
    });
    return buildId;
  },
  updateActiveBuild(charId, newData, defaultNewName = '自定义方案', uid = this._currentUid) {
    var avatarId = (0, _traveler.normalizeTravelerId)(charId || newData && newData.avatarId);
    var safeContent = (0, _buildFormat.projectAggregateBuild)(newData, {
      source: newData && newData.__buildSource
    });
    if (!avatarId || !isObject(safeContent)) return null;
    if (!Object.prototype.hasOwnProperty.call(safeContent, 'avatarId')) safeContent.avatarId = avatarId;
    var data = this.getAllData();
    var character = this._ensureGlobalCharacter(data, avatarId);
    this._ensureDefaultBuild(data, avatarId, false);
    var activeId = this._getActiveBuildId(data, uid, avatarId);
    var activeGlobalBuild = activeId && activeId !== 'enka' ? character.builds[activeId] : null;
    var isWritableCustom = activeId !== 'default' && activeId !== 'enka' && isObject(activeGlobalBuild);
    if (isWritableCustom) {
      activeGlobalBuild.type = 'custom';
      activeGlobalBuild.content = safeContent;
      activeGlobalBuild.updateTime = Date.now();
      data.lastGlobalModifiedAt = Date.now();
      this._saveAllData(data);
      emitBuildStorageUpdated(uid, avatarId, {
        type: 'update_active_build',
        buildId: activeId
      });
      return {
        mode: 'update',
        id: activeId
      };
    }
    var newBuildId = this._createCustomBuildId(character.builds);
    character.builds[newBuildId] = {
      type: 'custom',
      name: String(defaultNewName || '自定义方案'),
      updateTime: Date.now(),
      content: safeContent
    };
    this._ensureActiveContext(data, uid)[avatarId] = newBuildId;
    data.lastGlobalModifiedAt = Date.now();
    this._saveAllData(data);
    emitBuildStorageUpdated(uid, avatarId, {
      type: 'update_active_build',
      buildId: newBuildId
    });
    return {
      mode: 'create',
      id: newBuildId
    };
  },
  getBuildUsage(charId, buildId) {
    var avatarId = (0, _traveler.normalizeTravelerId)(charId);
    var normalizedBuildId = String(buildId || '').trim();
    if (!avatarId || !normalizedBuildId) return [];
    var data = this.getAllData();
    return Object.keys(data.activeBuildByContext).filter(contextKey => data.activeBuildByContext[contextKey] && data.activeBuildByContext[contextKey][avatarId] === normalizedBuildId).map(contextKey => contextKey);
  },
  deleteBuild(charId, buildId) {
    var avatarId = (0, _traveler.normalizeTravelerId)(charId);
    var normalizedBuildId = String(buildId || '').trim();
    if (!avatarId || !normalizedBuildId || normalizedBuildId === 'default' || normalizedBuildId === 'enka') {
      return false;
    }
    var data = this.getAllData();
    var character = data.globalCharacters[avatarId];
    if (!character || !isObject(character.builds) || !character.builds[normalizedBuildId]) return false;
    delete character.builds[normalizedBuildId];
    Object.keys(data.activeBuildByContext).forEach(contextKey => {
      var context = data.activeBuildByContext[contextKey];
      if (!context || context[avatarId] !== normalizedBuildId) return;
      var contextUid = contextKey === GLOBAL_CONTEXT_KEY ? null : contextKey;
      context[avatarId] = this._resolveFallbackBuildId(data, contextUid, avatarId, true) || '';
    });
    data.lastGlobalModifiedAt = Date.now();
    this._saveAllData(data);
    emitBuildStorageUpdated(this._currentUid, avatarId, {
      type: 'delete_build',
      buildId: normalizedBuildId,
      activeBuildId: this._getActiveBuildId(data, this._currentUid, avatarId)
    });
    return true;
  },
  save(key, value) {
    try {
      uni.setStorageSync(key, JSON.stringify(value));
    } catch (error) {
      console.error('StorageManager Save Error (可能空间已满):', error);
    }
  },
  get(key) {
    try {
      var value = uni.getStorageSync(key);
      return value ? JSON.parse(value) : null;
    } catch (error) {
      console.error('StorageManager Get Error:', error);
      return null;
    }
  }
};
