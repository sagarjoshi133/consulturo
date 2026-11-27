/** Broadcasts — independent page (was dashboard tab). `?new=1` auto-opens compose. */
import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { BroadcastsPanel } from '../src/admin-panels-lazy';
import { COLORS, FONTS } from '../src/theme';
import { goBackSafe } from '../src/nav';
import { AppErrorBoundary } from '../src/error-boundary';

export default function BroadcastsScreen() {
  const router = useRouter();
  const params = useLocalSearchParams<{ new?: string }>();
  const autoOpen = params?.new ? 1 : 0;
  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => goBackSafe(router)} style={styles.backBtn} testID="broadcasts-back">
          <Ionicons name="arrow-back" size={22} color={COLORS.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.title}>Broadcasts</Text>
      </View>
      <AppErrorBoundary panelMode label="Broadcasts">
        <BroadcastsPanel autoOpen={autoOpen} />
      </AppErrorBoundary>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: COLORS.bg },
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16, paddingVertical: 12, gap: 12 },
  backBtn: { padding: 4 },
  title: { ...FONTS.h2, fontSize: 19, color: COLORS.textPrimary },
});
