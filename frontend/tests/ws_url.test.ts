import assert from 'node:assert';
import { describe, test } from 'node:test';

import { buildWarRoomWebSocketUrl } from '../src/services/wsUrl.ts';

describe('buildWarRoomWebSocketUrl', () => {
  test('uses explicit wss:// VITE_WS_BASE_URL without duplicating path segments', () => {
    assert.strictEqual(
      buildWarRoomWebSocketUrl('trip-123', 'wst_abc', {
        wsBaseUrl: 'wss://travelmate-api.onrender.com',
        apiBaseUrl: 'https://other-host.example.com/api/v1',
      }),
      'wss://travelmate-api.onrender.com/api/v1/ws/trips/trip-123?ticket=wst_abc'
    );

    assert.strictEqual(
      buildWarRoomWebSocketUrl('trip-123', 'wst_abc', {
        wsBaseUrl: 'wss://travelmate-api.onrender.com/api/v1/ws/',
      }),
      'wss://travelmate-api.onrender.com/api/v1/ws/trips/trip-123?ticket=wst_abc'
    );

    assert.strictEqual(
      buildWarRoomWebSocketUrl('trip-123', 'wst_abc', {
        wsBaseUrl: 'ws://localhost:8001/api/v1/ws',
      }),
      'ws://localhost:8001/api/v1/ws/trips/trip-123?ticket=wst_abc'
    );
  });

  test('converts https:// and http:// in VITE_WS_BASE_URL to wss:// and ws://', () => {
    assert.strictEqual(
      buildWarRoomWebSocketUrl('trip-456', 'wst_xyz', {
        wsBaseUrl: 'https://travelmate-api.onrender.com/',
      }),
      'wss://travelmate-api.onrender.com/api/v1/ws/trips/trip-456?ticket=wst_xyz'
    );

    assert.strictEqual(
      buildWarRoomWebSocketUrl('trip-456', 'wst_xyz', {
        wsBaseUrl: 'http://127.0.0.1:8001/api/v1',
      }),
      'ws://127.0.0.1:8001/api/v1/ws/trips/trip-456?ticket=wst_xyz'
    );
  });

  test('derives wss:// origin from https:// VITE_API_BASE_URL when VITE_WS_BASE_URL is unset', () => {
    assert.strictEqual(
      buildWarRoomWebSocketUrl('trip-789', 'wst_tok', {
        wsBaseUrl: '',
        apiBaseUrl: 'https://travelmate-api.onrender.com/api/v1',
        location: { protocol: 'https:', host: 'travelmate-web.onrender.com' },
      }),
      'wss://travelmate-api.onrender.com/api/v1/ws/trips/trip-789?ticket=wst_tok'
    );
  });

  test('derives ws:// origin from http:// VITE_API_BASE_URL when VITE_WS_BASE_URL is unset', () => {
    assert.strictEqual(
      buildWarRoomWebSocketUrl('trip-789', 'wst_tok', {
        wsBaseUrl: null,
        apiBaseUrl: 'http://127.0.0.1:8001/api/v1/',
        location: { protocol: 'http:', host: 'localhost:5173' },
      }),
      'ws://127.0.0.1:8001/api/v1/ws/trips/trip-789?ticket=wst_tok'
    );
  });

  test('falls back to window.location when VITE_API_BASE_URL is relative (/api/v1)', () => {
    assert.strictEqual(
      buildWarRoomWebSocketUrl('trip-dev', 'wst_dev', {
        wsBaseUrl: '',
        apiBaseUrl: '/api/v1',
        location: { protocol: 'http:', host: 'localhost:5173' },
      }),
      'ws://localhost:5173/api/v1/ws/trips/trip-dev?ticket=wst_dev'
    );

    assert.strictEqual(
      buildWarRoomWebSocketUrl('trip-prod', 'wst_prod', {
        wsBaseUrl: '',
        apiBaseUrl: '/api/v1',
        location: { protocol: 'https:', host: 'travelmate.example.com' },
      }),
      'wss://travelmate.example.com/api/v1/ws/trips/trip-prod?ticket=wst_prod'
    );
  });

  test('URL-encodes tripId and ticket safely', () => {
    assert.strictEqual(
      buildWarRoomWebSocketUrl('trip id/1', 'wst+a=b', {
        wsBaseUrl: 'wss://api.travelmate.dev',
      }),
      'wss://api.travelmate.dev/api/v1/ws/trips/trip%20id%2F1?ticket=wst%2Ba%3Db'
    );
  });
});
