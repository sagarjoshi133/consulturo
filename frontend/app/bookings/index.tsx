/**
 * Bookings — independent full-screen page (previously a dashboard tab).
 * Hosts the existing BookingsPanel with a standard header + the shared
 * personal-message composer so the "message patient" action still works
 * outside the dashboard.
 */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import BookingsPanel from '../../src/dashboard/bookings-panel';
import MessageComposer from '../../src/message-composer-lazy';
import { COLORS, FONTS } from '../../src/theme';
import { goBackSafe } from '../../src/nav';
import { AppErrorBoundary } from '../../src/error-boundary';

export default function BookingsScreen() {
  const router = useRouter();
  const [msgOpen, setMsgOpen] = useState(false);
  const [msgRecipient, setMsgRecipient] = useState<any>(null);
  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => goBackSafe(router)} style={styles.backBtn} testID="bookings-back">
          <Ionicons name="arrow-back" size={22} color={COLORS.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.title}>Bookings</Text>
      </View>
      <AppErrorBoundary panelMode label="Bookings">
        <View style={styles.body}>
          <BookingsPanel onMessagePatient={(r) => { setMsgRecipient(r); setMsgOpen(true); }} />
        </View>
      </AppErrorBoundary>
      <MessageComposer visible={msgOpen} onClose={() => setMsgOpen(false)} initialRecipient={msgRecipient} />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: COLORS.bg },
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16, paddingVertical: 12, gap: 12 },
  backBtn: { padding: 4 },
  title: { ...FONTS.h2, fontSize: 19, color: COLORS.textPrimary },
  body: { flex: 1, paddingHorizontal: 12 },
});
