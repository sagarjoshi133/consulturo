/**
 * Analytics — independent full-screen page (previously a dashboard tab).
 * Simply hosts the existing AnalyticsPanel with a standard header so it
 * can be opened directly from Home / menu instead of /dashboard?tab=.
 */
import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { AnalyticsPanel } from '../src/analytics-panel-lazy';
import { COLORS, FONTS } from '../src/theme';
import { goBackSafe } from '../src/nav';
import { AppErrorBoundary } from '../src/error-boundary';

export default function AnalyticsScreen() {
  const router = useRouter();
  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => goBackSafe(router)} style={styles.backBtn} testID="analytics-back">
          <Ionicons name="arrow-back" size={22} color={COLORS.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.title}>Analytics</Text>
      </View>
      <AppErrorBoundary panelMode label="Analytics">
        <AnalyticsPanel />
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
