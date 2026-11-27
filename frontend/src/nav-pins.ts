/**
 * Shared "pinned menu items" store — lets the user pick which everyday
 * destinations stay visible at the top of the menu (web sidebar + mobile
 * More tab). Persisted in AsyncStorage (works on web + native). A tiny
 * module-level pub/sub keeps the sidebar and More tab in sync instantly
 * when a pin is toggled anywhere.
 *
 * Pins are keyed by the item's route string (stable + unique), e.g.
 * '/encounters', '/prescriptions'. Routes with query (?tab=) are kept
 * verbatim so they remain unique.
 */
import { useEffect, useState, useCallback } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';

const KEY = 'consulturo_nav_pins_v1';

// Sensible everyday defaults for a clinic (staff). Harmless for patients —
// they simply won't have these routes in their menu so nothing shows.
export const DEFAULT_PINS: string[] = [
  '/encounters',
  '/bookings',
  '/prescriptions',
  '/billing',
];

let _pins: string[] | null = null;
const _listeners = new Set<(p: string[]) => void>();

function _emit() {
  const snapshot = _pins ? [..._pins] : [...DEFAULT_PINS];
  _listeners.forEach((fn) => fn(snapshot));
}

async function _ensureLoaded() {
  if (_pins !== null) return;
  try {
    const raw = await AsyncStorage.getItem(KEY);
    _pins = raw ? JSON.parse(raw) : [...DEFAULT_PINS];
  } catch {
    _pins = [...DEFAULT_PINS];
  }
  _emit();
}

async function _persist() {
  try {
    await AsyncStorage.setItem(KEY, JSON.stringify(_pins || []));
  } catch {}
}

export function useNavPins() {
  const [pins, setPins] = useState<string[]>(_pins ?? DEFAULT_PINS);

  useEffect(() => {
    const fn = (p: string[]) => setPins(p);
    _listeners.add(fn);
    _ensureLoaded();
    if (_pins) setPins([..._pins]);
    return () => {
      _listeners.delete(fn);
    };
  }, []);

  const isPinned = useCallback((route: string) => pins.includes(route), [pins]);

  const toggle = useCallback((route: string) => {
    const cur = _pins ? [..._pins] : [...DEFAULT_PINS];
    const next = cur.includes(route)
      ? cur.filter((r) => r !== route)
      : [...cur, route];
    _pins = next;
    _emit();
    _persist();
  }, []);

  return { pins, isPinned, toggle };
}
