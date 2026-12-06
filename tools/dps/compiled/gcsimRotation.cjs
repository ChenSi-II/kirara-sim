// Generated from src/utils/gcsimRotation.js; see scripts/compile-rules.cjs.
"use strict";

Object.defineProperty(exports, "__esModule", {
  value: true
});
exports.flattenRotationLines = flattenRotationLines;
exports.getBasicGcsimActions = getBasicGcsimActions;
exports.normalizeActionCatalog = normalizeActionCatalog;
exports.normalizeRotationLine = normalizeRotationLine;
exports.normalizeRotationRecommendation = normalizeRotationRecommendation;
exports.serializeRotationLine = serializeRotationLine;
// Shared by the editor, persisted tasks and server recommendation adapter.
function getBasicGcsimActions() {
  return [{
    key: 'A',
    label: '普攻',
    action: 'attack'
  }, {
    key: 'C',
    label: '重击',
    action: 'charge'
  }, {
    key: 'D',
    label: '冲刺',
    action: 'dash'
  }, {
    key: 'E',
    label: '战技',
    action: 'skill'
  }, {
    key: 'Q',
    label: '元素爆发',
    action: 'burst'
  }];
}

// A comma inside skill[hold=1, ...] belongs to the action, not the rotation.
function splitRotationText(text, separator) {
  var parts = [];
  var start = 0;
  var depth = 0;
  var quote = '';
  for (var index = 0; index < text.length; index += 1) {
    var char = text[index];
    if (quote) {
      if (char === '\\') index += 1;else if (char === quote) quote = '';
    } else if (char === '"' || char === "'") quote = char;else if (char === '[') depth += 1;else if (char === ']') depth = Math.max(0, depth - 1);else if (char === separator && depth === 0) {
      parts.push(text.slice(start, index).trim());
      start = index + 1;
    }
  }
  parts.push(text.slice(start).trim());
  return parts.filter(Boolean);
}
function normalizeRotationLine(line) {
  if (line && Array.isArray(line.tokens)) {
    return {
      tokens: line.tokens.filter(Boolean).map(token => ({
        ...token,
        label: String(token.label || '').trim(),
        character: String(token.character || '').trim(),
        action: String(token.action || '').trim()
      })).filter(token => token.character && token.action)
    };
  }
  var tokens = [];
  if (typeof line === 'string') {
    splitRotationText(line.trim(), ';').forEach(statement => {
      var match = statement.match(/^(\S+)\s+([\s\S]+)$/);
      if (!match) return;
      splitRotationText(match[2], ',').forEach(action => {
        tokens.push({
          character: match[1],
          action,
          label: match[1] + ' ' + action
        });
      });
    });
  }
  return {
    tokens
  };
}
function serializeRotationLine(line) {
  var groups = [];
  normalizeRotationLine(line).tokens.forEach(token => {
    var last = groups[groups.length - 1];
    if (last && last.character === token.character) last.actions.push(token.action);else groups.push({
      character: token.character,
      actions: [token.action]
    });
  });
  return groups.length ? groups.map(group => group.character + ' ' + group.actions.join(', ')).join('; ') + ';' : '';
}
function flattenRotationLines(lines) {
  var tokens = [];
  (Array.isArray(lines) ? lines : []).forEach(line => {
    normalizeRotationLine(line).tokens.forEach(token => tokens.push(token));
  });
  return [{
    tokens
  }];
}
function contractError(message) {
  var error = new Error(message);
  error.code = 'INVALID_ROTATION_RESPONSE';
  return error;
}
function hasVersion(value) {
  return typeof value === 'string' && value.trim().length > 0 && value.length <= 200;
}
function normalizeActionCatalog(payload, characters) {
  if (!payload || payload.schemaVersion !== 1 || !hasVersion(payload.catalogVersion) || !hasVersion(payload.simulatorVersion) || !Array.isArray(payload.characters)) {
    throw contractError('动作目录格式或版本不受支持');
  }
  var entries = characters.map(character => {
    var matches = payload.characters.filter(entry => entry && entry.character === character.gcsimName);
    if (matches.length !== 1) throw contractError('动作目录缺少角色或包含重复角色');
    var entry = matches[0];
    if (entry.supported === false) {
      return {
        character: entry.character,
        supported: false,
        actions: [],
        reason: String(entry.reason || '模拟器暂不支持该角色')
      };
    }
    if (entry.supported !== true || !Array.isArray(entry.actions) || !entry.actions.length || entry.actions.length > 128) {
      throw contractError('角色动作目录不完整');
    }
    var keys = new Set();
    var actions = entry.actions.map(action => {
      if (!action || typeof action.key !== 'string' || !/^[a-zA-Z0-9_-]{1,100}$/.test(action.key) || keys.has(action.key) || typeof action.label !== 'string' || !action.label.trim() || typeof action.action !== 'string' || action.action.length > 1000 || !/^[a-z][a-z0-9_]*(?::[1-9]\d*)?(?:\s*\[[^\[\];{}\r\n]+\])?$/.test(action.action.trim())) {
        throw contractError('动作目录包含无效动作或重复标识');
      }
      keys.add(action.key);
      return {
        key: action.key,
        label: action.label.trim(),
        action: action.action.trim(),
        description: String(action.description || '')
      };
    });
    return {
      character: entry.character,
      supported: true,
      actions
    };
  });
  return {
    schemaVersion: 1,
    catalogVersion: payload.catalogVersion,
    simulatorVersion: payload.simulatorVersion,
    characters: entries
  };
}
function normalizeRotationRecommendation(payload, catalog, characters) {
  if (!payload || payload.schemaVersion !== 1 || payload.catalogVersion !== catalog.catalogVersion || payload.simulatorVersion !== catalog.simulatorVersion) {
    throw contractError('推荐与当前动作目录版本不一致，请重新获取');
  }
  if (payload.status === 'pending' || payload.status === 'unavailable') {
    return {
      status: payload.status,
      message: String(payload.message || '')
    };
  }
  var recommendation = payload.recommendation;
  if (payload.status !== 'ready' || !recommendation || !hasVersion(recommendation.id) || !['optimized', 'template', 'team_seed'].includes(recommendation.source) || !Array.isArray(recommendation.rotation) || !recommendation.rotation.length || recommendation.rotation.length > 512) {
    throw contractError('服务器未返回有效的推荐动作');
  }
  var tokens = recommendation.rotation.map(token => {
    var character = token && characters.find(item => item.gcsimName === token.character);
    var entry = character && catalog.characters.find(item => item.character === character.gcsimName);
    var action = entry && entry.supported && entry.actions.find(item => item.key === token.actionKey);
    if (!action) throw contractError('推荐包含队伍之外的角色或未知动作');
    return {
      character: character.gcsimName,
      actionKey: action.key,
      action: action.action,
      label: character.avatarName + ' ' + action.label
    };
  });
  var score = recommendation.score;
  var validScore = score && typeof score.meanDps === 'number' && Number.isFinite(score.meanDps) && score.meanDps >= 0 && Number.isInteger(score.iterations) && score.iterations > 0;
  return {
    status: 'ready',
    id: recommendation.id,
    source: recommendation.source,
    tokens,
    meanDps: validScore ? score.meanDps : null,
    iterations: validScore ? score.iterations : null
  };
}
