/**
 * 角色 Build 存储管理器（V4）
 *
 * - default/custom 为全局配置
 * - enka 按 UID 隔离，并分别保存只读 enkaBuild 与计算用 aggregateBuild
 * - activeBuildId 按 UID（或无 UID 的全局上下文）保存
 */

import { getDefaultBuildContentByAvatarId, clearDefaultBuildContentCacheByAvatarId } from './defaultBuildContent.js';
import { getCustomAvatarById, buildCustomAvatarDefaultBuild } from './customAvatarStore.js';
import { projectAggregateBuild } from './buildFormat.js';
import { normalizeTravelerId } from './traveler.js';
import { normalizeTravelerStorage } from './travelerStorage.js';

const STORAGE_KEY = 'GENSHIN_CALC_DATA';
const ACTIVE_UID_KEY = 'CURRENT_ACTIVE_UID';
const LEGACY_LOCAL_DRAFT_UID = '__local_build_uid__';
const GLOBAL_CONTEXT_KEY = '__global__';
const STORAGE_SCHEMA_VERSION = 4;
const BUILD_STORAGE_UPDATED_EVENT = 'BUILD_STORAGE_UPDATED';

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
    const normalizedAvatarId = String(avatarId || '').trim();
    if (!normalizedAvatarId) return;

    uni.$emit(BUILD_STORAGE_UPDATED_EVENT, {
        uid: String(uid || ''),
        avatarId: normalizedAvatarId,
        ...extra
    });
}

export const StorageManager = {
    _currentUid: (() => {
        const stored = String(uni.getStorageSync(ACTIVE_UID_KEY) || '').trim();
        return stored && stored !== LEGACY_LOCAL_DRAFT_UID ? stored : null;
    })(),

    setCurrentUid(uid) {
        const normalizedUid = String(uid || '').trim();
        this._currentUid = normalizedUid && normalizedUid !== LEGACY_LOCAL_DRAFT_UID
            ? normalizedUid
            : null;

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
        const safeData = isObject(data) ? data : createEmptyStorage();
        safeData.schemaVersion = STORAGE_SCHEMA_VERSION;
        if (!isObject(safeData.globalCharacters)) safeData.globalCharacters = {};
        if (!isObject(safeData.enkaUsers)) safeData.enkaUsers = {};
        if (!isObject(safeData.activeBuildByContext)) safeData.activeBuildByContext = {};
        if (!Number.isFinite(Number(safeData.lastGlobalModifiedAt))) safeData.lastGlobalModifiedAt = 0;
        normalizeTravelerStorage(safeData);

        Object.keys(safeData.globalCharacters).forEach((avatarId) => {
            const character = safeData.globalCharacters[avatarId];
            if (!isObject(character)) return;
            if (!isObject(character.builds)) character.builds = {};
            Object.keys(character.builds).forEach((buildId) => {
                const record = character.builds[buildId];
                if (!isObject(record)) return;
                record.content = projectAggregateBuild(record.content || {}, {
                    source: record.content && record.content.__buildSource
                });
                if (!record.content.avatarId) record.content.avatarId = avatarId;
            });
        });

        Object.keys(safeData.enkaUsers).forEach((uid) => {
            const user = safeData.enkaUsers[uid];
            if (!isObject(user)) return;
            if (!isObject(user.characters)) user.characters = {};
            Object.keys(user.characters).forEach((avatarId) => {
                const record = user.characters[avatarId];
                if (!isObject(record)) return;
                const legacyContent = isObject(record.content) ? record.content : {};
                const enkaBuild = isObject(record.enkaBuild)
                    ? record.enkaBuild
                    : (isObject(record.rawBuild) ? record.rawBuild : legacyContent);
                const aggregateSource = isObject(record.aggregateBuild)
                    ? record.aggregateBuild
                    : (legacyContent.avatarId ? legacyContent : enkaBuild);
                record.enkaBuild = this._deepClone(enkaBuild || {});
                record.aggregateBuild = projectAggregateBuild(aggregateSource || {}, { source: 'enka' });
                if (!record.enkaBuild.avatarId) record.enkaBuild.avatarId = avatarId;
                if (!record.aggregateBuild.avatarId) record.aggregateBuild.avatarId = avatarId;
                delete record.content;
                delete record.rawBuild;
            });
        });
        return safeData;
    },

    _migrateV3Data(v3Data) {
        const source = isObject(v3Data) ? this._deepClone(v3Data) : {};
        const nextData = createEmptyStorage();
        nextData.globalCharacters = isObject(source.globalCharacters) ? source.globalCharacters : {};
        nextData.enkaUsers = isObject(source.enkaUsers) ? source.enkaUsers : {};
        nextData.activeBuildByContext = isObject(source.activeBuildByContext) ? source.activeBuildByContext : {};
        nextData.lastGlobalModifiedAt = Number(source.lastGlobalModifiedAt || 0);
        return this._normalizeV4(nextData);
    },

    _isLegacyEnkaBuild(buildId, buildRecord) {
        const content = isObject(buildRecord && buildRecord.content) ? buildRecord.content : {};
        const source = String(content.__buildSource || '').trim().toLowerCase();
        const name = String(buildRecord && buildRecord.name || '').trim();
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
        const baseId = String(requestedId || '').trim() || `custom_${Date.now()}`;
        if (!globalBuilds[baseId] || this._buildRecordsEqual(globalBuilds[baseId], buildRecord)) {
            return baseId;
        }

        const uidSuffix = String(uid || 'legacy').replace(/[^a-zA-Z0-9_]/g, '_');
        let candidate = `${baseId}_${uidSuffix}`;
        let index = 2;
        while (globalBuilds[candidate] && !this._buildRecordsEqual(globalBuilds[candidate], buildRecord)) {
            candidate = `${baseId}_${uidSuffix}_${index}`;
            index += 1;
        }
        return candidate;
    },

    _migrateLegacyData(legacyData) {
        const nextData = createEmptyStorage();
        const source = isObject(legacyData) ? legacyData : {};

        Object.keys(source).forEach((legacyUid) => {
            const userData = isObject(source[legacyUid]) ? source[legacyUid] : {};
            const characters = isObject(userData.characters) ? userData.characters : {};
            const isGlobalContext = legacyUid === LEGACY_LOCAL_DRAFT_UID;
            const contextKey = isGlobalContext ? GLOBAL_CONTEXT_KEY : String(legacyUid);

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

            Object.keys(characters).forEach((rawAvatarId) => {
                const avatarId = String(rawAvatarId || '').trim();
                if (!avatarId) return;

                const legacyCharacter = isObject(characters[rawAvatarId]) ? characters[rawAvatarId] : {};
                const legacyBuilds = isObject(legacyCharacter.builds) ? legacyCharacter.builds : {};
                const migratedIdMap = {};

                Object.keys(legacyBuilds).forEach((legacyBuildId) => {
                    const sourceRecord = isObject(legacyBuilds[legacyBuildId])
                        ? this._deepClone(legacyBuilds[legacyBuildId])
                        : null;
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
                        const globalBuilds = this._ensureGlobalCharacter(nextData, avatarId).builds;
                        sourceRecord.type = 'default';
                        sourceRecord.name = String(sourceRecord.name || '系统推荐');
                        if (!globalBuilds.default || Number(sourceRecord.updateTime || 0) > Number(globalBuilds.default.updateTime || 0)) {
                            globalBuilds.default = sourceRecord;
                        }
                        migratedIdMap[legacyBuildId] = 'default';
                        return;
                    }

                    sourceRecord.type = 'custom';
                    const globalBuilds = this._ensureGlobalCharacter(nextData, avatarId).builds;
                    const migratedId = this._resolveMigratedCustomId(
                        globalBuilds,
                        legacyBuildId,
                        contextKey,
                        sourceRecord
                    );
                    globalBuilds[migratedId] = sourceRecord;
                    migratedIdMap[legacyBuildId] = migratedId;
                });

                const legacyActiveId = String(legacyCharacter.activeBuildId || 'default');
                const migratedActiveId = migratedIdMap[legacyActiveId]
                    || (nextData.enkaUsers[contextKey]
                        && nextData.enkaUsers[contextKey].characters[avatarId]
                        ? 'enka'
                        : 'default');
                nextData.activeBuildByContext[contextKey][avatarId] = migratedActiveId;
            });
        });

        Object.keys(nextData.globalCharacters).forEach((avatarId) => {
            this._ensureDefaultBuild(nextData, avatarId, false);
        });

        return this._normalizeV4(nextData);
    },

    getAllData() {
        const rawData = uni.getStorageSync(STORAGE_KEY) || {};
        if (Number(rawData.schemaVersion) === STORAGE_SCHEMA_VERSION) {
            const needsTravelerMigration = rawData.travelerIdentityVersion !== 1;
            const normalized = this._normalizeV4(rawData);
            if (needsTravelerMigration) this._saveAllData(normalized);
            return normalized;
        }
        if (Number(rawData.schemaVersion) === 3) {
            const migratedV3 = this._migrateV3Data(rawData);
            this._saveAllData(migratedV3);
            return migratedV3;
        }

        const migrated = this._migrateLegacyData(rawData);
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
        const normalizedUid = String(uid || '').trim();
        return normalizedUid && normalizedUid !== LEGACY_LOCAL_DRAFT_UID
            ? normalizedUid
            : GLOBAL_CONTEXT_KEY;
    },

    _ensureActiveContext(data, uid = this._currentUid) {
        const contextKey = this._getContextKey(uid);
        if (!isObject(data.activeBuildByContext[contextKey])) {
            data.activeBuildByContext[contextKey] = {};
        }
        return data.activeBuildByContext[contextKey];
    },

    _ensureGlobalCharacter(data, avatarId) {
        if (!isObject(data.globalCharacters[avatarId])) {
            data.globalCharacters[avatarId] = { avatarId, builds: {} };
        }
        if (!isObject(data.globalCharacters[avatarId].builds)) {
            data.globalCharacters[avatarId].builds = {};
        }
        return data.globalCharacters[avatarId];
    },

    _getDefaultBuildContent(avatarId) {
        clearDefaultBuildContentCacheByAvatarId(avatarId);
        let content = getDefaultBuildContentByAvatarId(avatarId);
        if (!content) {
            const customAvatar = getCustomAvatarById(avatarId);
            if (customAvatar) {
                content = isObject(customAvatar.defaultBuild)
                    ? this._deepClone(customAvatar.defaultBuild)
                    : buildCustomAvatarDefaultBuild(customAvatar);
            }
        }
        return content;
    },

    _ensureDefaultBuild(data, avatarId, refresh = false) {
        const character = this._ensureGlobalCharacter(data, avatarId);
        if (character.builds.default && !refresh) return character.builds.default;

        const content = this._getDefaultBuildContent(avatarId);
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
        const normalizedUid = String(uid || '').trim();
        if (!normalizedUid) return null;
        const user = data.enkaUsers[normalizedUid];
        return user && isObject(user.characters) && isObject(user.characters[avatarId])
            ? user.characters[avatarId]
            : null;
    },

    _getGlobalBuild(data, avatarId, buildId) {
        const character = data.globalCharacters[avatarId];
        return character && isObject(character.builds) && isObject(character.builds[buildId])
            ? character.builds[buildId]
            : null;
    },

    _isBuildAvailable(data, uid, avatarId, buildId) {
        if (buildId === 'enka') return !!this._getEnkaBuild(data, uid, avatarId);
        return !!this._getGlobalBuild(data, avatarId, buildId);
    },

    _getRecentCustomBuildId(data, avatarId) {
        const character = data.globalCharacters[avatarId];
        const builds = character && isObject(character.builds) ? character.builds : {};
        return Object.keys(builds)
            .filter((buildId) => buildId !== 'default' && builds[buildId] && builds[buildId].type !== 'enka')
            .sort((left, right) => Number(builds[right].updateTime || 0) - Number(builds[left].updateTime || 0))[0] || '';
    },

    _resolveFallbackBuildId(data, uid, avatarId, preferEnka = false) {
        if (preferEnka && this._getEnkaBuild(data, uid, avatarId)) return 'enka';

        const globalActive = data.activeBuildByContext[GLOBAL_CONTEXT_KEY]
            && data.activeBuildByContext[GLOBAL_CONTEXT_KEY][avatarId];
        if (globalActive && globalActive !== 'enka' && this._isBuildAvailable(data, uid, avatarId, globalActive)) {
            return globalActive;
        }
        if (this._getGlobalBuild(data, avatarId, 'default')) return 'default';
        if (this._getEnkaBuild(data, uid, avatarId)) return 'enka';
        return this._getRecentCustomBuildId(data, avatarId);
    },

    _getActiveBuildId(data, uid, avatarId) {
        const contextKey = this._getContextKey(uid);
        const activeId = data.activeBuildByContext[contextKey]
            && String(data.activeBuildByContext[contextKey][avatarId] || '').trim();
        if (activeId && this._isBuildAvailable(data, uid, avatarId, activeId)) return activeId;
        return this._resolveFallbackBuildId(data, uid, avatarId, false);
    },

    _getBuildRecord(data, uid, avatarId, buildId) {
        return buildId === 'enka'
            ? this._getEnkaBuild(data, uid, avatarId)
            : this._getGlobalBuild(data, avatarId, buildId);
    },

    _getBuildAggregateContent(buildRecord, buildId) {
        if (!isObject(buildRecord)) return null;
        if (buildId === 'enka') {
            return isObject(buildRecord.aggregateBuild) ? buildRecord.aggregateBuild : null;
        }
        return isObject(buildRecord.content) ? buildRecord.content : null;
    },

    getUidList() {
        const data = this.getAllData();
        const globalIds = Object.keys(data.globalCharacters);
        return Object.keys(data.enkaUsers).map((uid) => {
            const user = data.enkaUsers[uid] || {};
            const enkaIds = isObject(user.characters) ? Object.keys(user.characters) : [];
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
        const normalizedUid = String(uid || '').trim();
        if (!/^\d{9,10}$/.test(normalizedUid) || !Array.isArray(avatarList)) {
            throw new Error('INVALID_ENKA_SAVE_INPUT');
        }

        const data = this.getAllData();
        const now = Date.now();
        if (!isObject(data.enkaUsers[normalizedUid])) {
            data.enkaUsers[normalizedUid] = {
                uid: normalizedUid,
                nickname: '',
                lastUpdate: 0,
                lastEnkaSyncAt: 0,
                characters: {}
            };
        }
        const user = data.enkaUsers[normalizedUid];
        if (!isObject(user.characters)) user.characters = {};
        user.nickname = String(playerNickname || '旅行者');

        const activeContext = this._ensureActiveContext(data, normalizedUid);
        const updatedAvatarIds = [];
        avatarList.forEach((newCharacter) => {
            const parsedEnkaBuild = isObject(newCharacter && newCharacter.enkaBuild)
                ? newCharacter.enkaBuild
                : newCharacter;
            const parsedAggregateBuild = isObject(newCharacter && newCharacter.aggregateBuild)
                ? newCharacter.aggregateBuild
                : projectAggregateBuild(parsedEnkaBuild || {}, { source: 'enka' });
            const avatarId = String(
                newCharacter && newCharacter.avatarId
                || parsedAggregateBuild && parsedAggregateBuild.avatarId
                || parsedEnkaBuild && parsedEnkaBuild.avatarId
                || ''
            ).trim();
            if (!avatarId || !isObject(newCharacter)) return;

            user.characters[avatarId] = {
                avatarId,
                type: 'enka',
                name: 'Enka 同步',
                updateTime: now,
                enkaBuild: this._deepClone(parsedEnkaBuild),
                aggregateBuild: projectAggregateBuild(parsedAggregateBuild, { source: 'enka' })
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
        const data = this.getAllData();
        const globalIds = Object.keys(data.globalCharacters);
        const normalizedUid = String(uid || '').trim();
        const user = normalizedUid ? data.enkaUsers[normalizedUid] : null;
        const enkaIds = user && isObject(user.characters) ? Object.keys(user.characters) : [];
        return Array.from(new Set(globalIds.concat(enkaIds)));
    },

    getEnkaAvatarIds(uid = this._currentUid) {
        const data = this.getAllData();
        const normalizedUid = String(uid || '').trim();
        const user = normalizedUid ? data.enkaUsers[normalizedUid] : null;
        return user && isObject(user.characters) ? Object.keys(user.characters) : [];
    },

    getEnkaBuildSnapshot(uid = this._currentUid) {
        const data = this.getAllData();
        const normalizedUid = String(uid || '').trim();
        const user = normalizedUid ? data.enkaUsers[normalizedUid] : null;
        const characters = user && isObject(user.characters) ? user.characters : {};
        const avatarIds = Object.keys(characters);
        const builds = {};

        avatarIds.forEach((avatarId) => {
            const record = characters[avatarId];
            builds[avatarId] = record && isObject(record.enkaBuild)
                ? this._deepClone(record.enkaBuild)
                : null;
        });

        return {
            uid: normalizedUid,
            avatarIds,
            builds
        };
    },

    getCharacters(uid = this._currentUid) {
        return this.getStoredAvatarIds(uid).map((avatarId) => ({
            avatarId,
            activeBuildId: this.getActiveBuildMeta(avatarId, uid)?.buildId || '',
            builds: this.getAvailableBuilds(avatarId, uid)
        }));
    },

    getAvailableBuilds(charId, uid = this._currentUid) {
        const avatarId = normalizeTravelerId(charId);
        if (!avatarId) return [];

        const data = this.getAllData();
        const activeBuildId = this._getActiveBuildId(data, uid, avatarId);
        const result = [];
        const enkaBuild = this._getEnkaBuild(data, uid, avatarId);
        if (enkaBuild) {
            result.push({
                ...this._deepClone(enkaBuild),
                content: this._deepClone(enkaBuild.aggregateBuild || {}),
                buildId: 'enka',
                type: 'enka',
                isActive: activeBuildId === 'enka'
            });
        }

        const character = data.globalCharacters[avatarId];
        const globalBuilds = character && isObject(character.builds) ? character.builds : {};
        Object.keys(globalBuilds).forEach((buildId) => {
            const build = globalBuilds[buildId];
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
        const avatarId = normalizeTravelerId(charId);
        if (!avatarId) return { ok: false, reason: 'invalid_char_id' };

        const data = this.getAllData();
        const existed = !!data.globalCharacters[avatarId];
        const defaultBuild = this._ensureDefaultBuild(data, avatarId, true);
        if (!defaultBuild) return { ok: false, reason: 'missing_default_build' };

        const activeContext = this._ensureActiveContext(data, this._currentUid);
        const currentActive = this._getActiveBuildId(data, this._currentUid, avatarId);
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
        const avatarId = normalizeTravelerId(charId);
        if (!avatarId) return null;

        const data = this.getAllData();
        const activeBuildId = this._getActiveBuildId(data, uid, avatarId);
        const build = activeBuildId ? this._getBuildRecord(data, uid, avatarId, activeBuildId) : null;
        const aggregateContent = this._getBuildAggregateContent(build, activeBuildId);
        if (aggregateContent) return this._deepClone(aggregateContent);

        const fallback = getDefaultBuildContentByAvatarId(avatarId);
        return isObject(fallback) ? this._deepClone(fallback) : null;
    },

    getActiveBuildMeta(charId, uid = this._currentUid) {
        const avatarId = normalizeTravelerId(charId);
        if (!avatarId) return null;

        const data = this.getAllData();
        const activeBuildId = this._getActiveBuildId(data, uid, avatarId);
        const build = activeBuildId ? this._getBuildRecord(data, uid, avatarId, activeBuildId) : null;
        const aggregateContent = this._getBuildAggregateContent(build, activeBuildId);
        if (aggregateContent) {
            return {
                buildId: activeBuildId,
                buildName: String(build.name || ''),
                type: activeBuildId === 'enka' ? 'enka' : (activeBuildId === 'default' ? 'default' : 'custom'),
                isStored: true,
                isFallbackDefault: false,
                source: String(aggregateContent.__buildSource || '')
            };
        }

        const fallback = getDefaultBuildContentByAvatarId(avatarId);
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
        const avatarId = normalizeTravelerId(charId);
        if (!avatarId) return null;
        const data = this.getAllData();
        const build = this._getEnkaBuild(data, uid, avatarId);
        return build && isObject(build.enkaBuild) ? this._deepClone(build.enkaBuild) : null;
    },

    setActiveBuild(charId, buildId, uid = this._currentUid) {
        const avatarId = normalizeTravelerId(charId);
        const normalizedBuildId = String(buildId || '').trim();
        if (!avatarId || !normalizedBuildId) return false;

        const data = this.getAllData();
        if (normalizedBuildId === 'default' && !this._getGlobalBuild(data, avatarId, 'default')) {
            this._ensureDefaultBuild(data, avatarId, false);
        }
        if (!this._isBuildAvailable(data, uid, avatarId, normalizedBuildId)) return false;

        const activeContext = this._ensureActiveContext(data, uid);
        activeContext[avatarId] = normalizedBuildId;
        this._saveAllData(data);
        emitBuildStorageUpdated(uid, avatarId, {
            type: 'set_active_build',
            buildId: normalizedBuildId
        });
        return true;
    },

    _createCustomBuildId(globalBuilds) {
        const baseId = `custom_${Date.now()}`;
        let buildId = baseId;
        let index = 2;
        while (globalBuilds[buildId]) {
            buildId = `${baseId}_${index}`;
            index += 1;
        }
        return buildId;
    },

    saveNewBuild(charId, buildName, charData, uid = this._currentUid) {
        const avatarId = normalizeTravelerId(charId);
        const safeContent = projectAggregateBuild(charData, {
            source: charData && charData.__buildSource
        });
        if (!avatarId || !isObject(safeContent)) return null;

        const data = this.getAllData();
        const character = this._ensureGlobalCharacter(data, avatarId);
        this._ensureDefaultBuild(data, avatarId, false);
        const buildId = this._createCustomBuildId(character.builds);
        character.builds[buildId] = {
            type: 'custom',
            name: String(buildName || '自定义方案'),
            updateTime: Date.now(),
            content: safeContent
        };
        this._ensureActiveContext(data, uid)[avatarId] = buildId;
        data.lastGlobalModifiedAt = Date.now();
        this._saveAllData(data);
        emitBuildStorageUpdated(uid, avatarId, { type: 'save_new_build', buildId });
        return buildId;
    },

    updateActiveBuild(charId, newData, defaultNewName = '自定义方案', uid = this._currentUid) {
        const avatarId = normalizeTravelerId(charId || (newData && newData.avatarId));
        const safeContent = projectAggregateBuild(newData, {
            source: newData && newData.__buildSource
        });
        if (!avatarId || !isObject(safeContent)) return null;
        if (!Object.prototype.hasOwnProperty.call(safeContent, 'avatarId')) safeContent.avatarId = avatarId;

        const data = this.getAllData();
        const character = this._ensureGlobalCharacter(data, avatarId);
        this._ensureDefaultBuild(data, avatarId, false);
        const activeId = this._getActiveBuildId(data, uid, avatarId);
        const activeGlobalBuild = activeId && activeId !== 'enka'
            ? character.builds[activeId]
            : null;
        const isWritableCustom = activeId !== 'default'
            && activeId !== 'enka'
            && isObject(activeGlobalBuild);

        if (isWritableCustom) {
            activeGlobalBuild.type = 'custom';
            activeGlobalBuild.content = safeContent;
            activeGlobalBuild.updateTime = Date.now();
            data.lastGlobalModifiedAt = Date.now();
            this._saveAllData(data);
            emitBuildStorageUpdated(uid, avatarId, { type: 'update_active_build', buildId: activeId });
            return { mode: 'update', id: activeId };
        }

        const newBuildId = this._createCustomBuildId(character.builds);
        character.builds[newBuildId] = {
            type: 'custom',
            name: String(defaultNewName || '自定义方案'),
            updateTime: Date.now(),
            content: safeContent
        };
        this._ensureActiveContext(data, uid)[avatarId] = newBuildId;
        data.lastGlobalModifiedAt = Date.now();
        this._saveAllData(data);
        emitBuildStorageUpdated(uid, avatarId, { type: 'update_active_build', buildId: newBuildId });
        return { mode: 'create', id: newBuildId };
    },

    getBuildUsage(charId, buildId) {
        const avatarId = normalizeTravelerId(charId);
        const normalizedBuildId = String(buildId || '').trim();
        if (!avatarId || !normalizedBuildId) return [];
        const data = this.getAllData();
        return Object.keys(data.activeBuildByContext)
            .filter((contextKey) => data.activeBuildByContext[contextKey]
                && data.activeBuildByContext[contextKey][avatarId] === normalizedBuildId)
            .map((contextKey) => contextKey);
    },

    deleteBuild(charId, buildId) {
        const avatarId = normalizeTravelerId(charId);
        const normalizedBuildId = String(buildId || '').trim();
        if (!avatarId || !normalizedBuildId || normalizedBuildId === 'default' || normalizedBuildId === 'enka') {
            return false;
        }

        const data = this.getAllData();
        const character = data.globalCharacters[avatarId];
        if (!character || !isObject(character.builds) || !character.builds[normalizedBuildId]) return false;

        delete character.builds[normalizedBuildId];
        Object.keys(data.activeBuildByContext).forEach((contextKey) => {
            const context = data.activeBuildByContext[contextKey];
            if (!context || context[avatarId] !== normalizedBuildId) return;
            const contextUid = contextKey === GLOBAL_CONTEXT_KEY ? null : contextKey;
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
            const value = uni.getStorageSync(key);
            return value ? JSON.parse(value) : null;
        } catch (error) {
            console.error('StorageManager Get Error:', error);
            return null;
        }
    }
};
