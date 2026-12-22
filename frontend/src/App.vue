<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMenu, ElMenuItem, ElSubMenu, ElIcon, ElAvatar, ElDropdown, ElDropdownMenu, ElDropdownItem, ElTooltip, ElAside, ElButton, ElContainer, ElDrawer, ElHeader, ElInput, ElAutocomplete, ElMain, ElTag } from 'element-plus'
import {
  Monitor, Warning, DataAnalysis, Collection, Setting, User, Lock, SwitchButton, Moon, Sunny, Bell, Message, ArrowRight, FullScreen, Fold, Expand, DataBoard, Document, Cpu, TrendCharts, InfoFilled, QuestionFilled, Close
} from '@element-plus/icons-vue'
import { useUIStore } from '@/stores'
import { useAuthStore } from '@/stores'
import { authApi, legalApi } from '@/api'
import SidebarComponent from '@/components/SidebarComponent.vue'

const router = useRouter()
const route = useRoute()
const uiStore = useUIStore()
const authStore = useAuthStore()
onMounted(async () => {
  uiStore.initTheme()
  if (!authStore.token) return
  try {
    const { data } = await authApi.getProfile()
    authStore.user = data
  } catch {
    authStore.logout()
  }
})

const isCollapsed = ref(false)
const isMobile = ref(false)
const sidebarVisible = ref(false)
const activeMenu = ref(route.path)
const searchQuery = ref('')
const isLoginRoute = computed(() => route.name === 'Login')
const isPublicInfoRoute = computed(() => Boolean(route.meta.infoPage))
let globalSearchSequence = 0

async function fetchGlobalSuggestions(query, callback) {
  const trimmedQuery = query.trim()
  const requestSequence = ++globalSearchSequence
  if (trimmedQuery.length < 2) return callback([])
  try {
    const { data } = await legalApi.getLegalArticles({ search: trimmedQuery, page: 1, page_size: 5 })
    if (requestSequence !== globalSearchSequence) return
    callback((data.data || []).map((article) => ({
      value: `${article.document_title}${article.article_number ? ` · ${article.article_number}` : ''}`,
      query: trimmedQuery,
    })))
  } catch {
    if (requestSequence === globalSearchSequence) callback([])
  }
}

function openGlobalSearch(suggestion) {
  const query = suggestion?.query || searchQuery.value.trim()
  if (!query) return
  searchQuery.value = query
  router.push({ path: '/legal-library', query: { search: query } })
}

function checkMobile() {
  isMobile.value = window.innerWidth <= 768
  if (!isMobile.value) sidebarVisible.value = false
}

onMounted(() => {
  checkMobile()
  window.addEventListener('resize', checkMobile)
})

watch(() => route.path, path => {
  activeMenu.value = path
  if (isMobile.value) sidebarVisible.value = false
})
const notifications = computed(() => uiStore.notifications)

const unreadCount = computed(() => notifications.value.filter(n => !n.read).length)

const menuItems = [
  { path: '/dashboard', label: 'Dashboard', icon: Monitor },
  { path: '/conflict-checker', label: 'Conflict Checker', icon: Warning },
  { path: '/dss-panel', label: 'DSS Panel', icon: DataAnalysis },
  { path: '/legal-library', label: 'Legal Library', icon: Collection },
  { path: '/profile', label: 'Profil & Akun', icon: User },
  { path: '/settings', label: 'Pengaturan', icon: Setting },
]

function handleMenuClick(item) {
  activeMenu.value = item.path
  router.push(item.path)
}

function handleSelect(key, keyPath) {
  activeMenu.value = key
  router.push(key)
}

function toggleSidebar() {
  if (isMobile.value) {
    sidebarVisible.value = !sidebarVisible.value
  } else {
    isCollapsed.value = !isCollapsed.value
    uiStore.setSidebarCollapsed(isCollapsed.value)
  }
}

function handleLogout() {
  authStore.logout()
  router.push('/login')
}

function handleNotificationClick(notification) {
  uiStore.markAsRead(notification.id)
}

function markAllRead() {
  uiStore.markAllNotificationsRead()
}

function notificationTime(notification) {
  if (!notification.createdAt) return ''
  const elapsed = Math.max(0, Date.now() - new Date(notification.createdAt).getTime())
  const minutes = Math.floor(elapsed / 60000)
  if (minutes < 1) return 'Baru saja'
  if (minutes < 60) return `${minutes} menit lalu`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} jam lalu`
  const days = Math.floor(hours / 24)
  return `${days} hari lalu`
}

function getNotificationTypeClass(type) {
  const classes = {
    warning: 'warning',
    success: 'success',
    info: 'info',
    danger: 'danger',
  }
  return classes[type] || 'info'
}
</script>

<template>
  <el-container class="app-container">
    <el-drawer
      v-if="isMobile && !isLoginRoute && !isPublicInfoRoute"
      v-model="sidebarVisible"
      direction="ltr"
      :size="280"
      :with-header="false"
      class="mobile-sidebar-drawer"
    >
      <SidebarComponent :collapsed="false" @navigate="sidebarVisible = false" />
    </el-drawer>

    <el-aside v-if="!isMobile && !isLoginRoute && !isPublicInfoRoute" :width="isCollapsed ? '64px' : '280px'">
      <SidebarComponent :collapsed="isCollapsed" />
    </el-aside>

    <el-container class="app-body">
      <el-header v-if="!isLoginRoute && !isPublicInfoRoute" class="header">
        <div class="header-left">
          <el-button
            v-if="isMobile"
            class="sidebar-toggle"
            @click="toggleSidebar"
            circle
            size="small"
          >
            <el-icon><Fold /></el-icon>
          </el-button>
          <el-button
            v-else-if="!isCollapsed"
            class="sidebar-toggle"
            @click="toggleSidebar"
            circle
            size="small"
          >
            <el-icon><Fold /></el-icon>
          </el-button>
          <el-button
            v-else
            class="sidebar-toggle"
            @click="toggleSidebar"
            circle
            size="small"
          >
            <el-icon><Expand /></el-icon>
          </el-button>

          <h1 v-show="!isCollapsed" class="page-crumb">
            {{ getPageTitle() }}
          </h1>
        </div>

        <div class="header-actions">
          <el-button circle size="small" class="theme-toggle" @click="uiStore.toggleTheme">
            <el-icon><Moon v-if="uiStore.theme === 'light'" /><Sunny v-else /></el-icon>
          </el-button>

          <div class="search-box">
            <el-autocomplete
              v-model="searchQuery"
              :fetch-suggestions="fetchGlobalSuggestions"
              :debounce="250"
              :trigger-on-focus="false"
              :fit-input-width="true"
              popper-class="global-search-popper"
              value-key="value"
              placeholder="Cari pasal, UU, atau kontradiksi..."
              size="small"
              prefix-icon="Search"
              clearable
              @select="openGlobalSearch"
              @keyup.enter="openGlobalSearch()"
            />
          </div>

          <el-dropdown trigger="click">
            <span class="notification-btn">
              <el-icon><Bell /></el-icon>
              <span v-if="unreadCount > 0" class="notification-badge">{{ unreadCount }}</span>
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <div class="notification-header">
                  <span>Notifikasi</span>
                  <el-button v-if="unreadCount > 0" size="small" link @click="markAllRead">Tandai semua dibaca</el-button>
                </div>
                <div class="notification-list">
                  <div v-if="notifications.length === 0" class="notification-empty">Belum ada notifikasi.</div>
                  <el-dropdown-item
                    v-for="notif in notifications"
                    :key="notif.id"
                    :class="{ unread: !notif.read }"
                    @click="handleNotificationClick(notif)"
                  >
                    <div class="notification-item">
                      <el-tag :type="getNotificationTypeClass(notif.type)" size="small" effect="plain" class="notif-type">{{ notif.type }}</el-tag>
                      <div class="notif-content">
                        <div class="notif-title">{{ notif.title }}</div>
                        <div class="notif-message">{{ notif.message }}</div>
                        <div class="notif-time">{{ notificationTime(notif) }}</div>
                      </div>
                      <el-button class="notif-dismiss" text circle size="small" aria-label="Tutup notifikasi" @click.stop="uiStore.removeNotification(notif.id)">
                        <el-icon><Close /></el-icon>
                      </el-button>
                    </div>
                  </el-dropdown-item>
                </div>
              </el-dropdown-menu>
            </template>
          </el-dropdown>

          <el-dropdown trigger="click">
            <span class="user-dropdown-trigger">
              <el-avatar size="small" src="https://cube.elemecdn.com/3/7c/3ea6beec64369c2642b92c6726f1epng.png" />
              <span v-show="!isCollapsed" class="username">{{ authStore.user?.full_name || authStore.user?.email || 'Akun' }}</span>
              <el-icon class="caret-icon"><Message /></el-icon>
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item @click="router.push('/profile')">
                  <el-icon><User /></el-icon>
                  <span>Profil</span>
                </el-dropdown-item>
                <el-dropdown-item @click="router.push('/profile#security')">
                  <el-icon><Lock /></el-icon>
                  <span>Keamanan</span>
                </el-dropdown-item>
                <el-dropdown-item @click="router.push('/tentang')">
                  <el-icon><InfoFilled /></el-icon>
                  <span>Tentang</span>
                </el-dropdown-item>
                <el-dropdown-item @click="router.push('/privasi-cookies')">
                  <el-icon><Document /></el-icon>
                  <span>Privasi &amp; Cookies</span>
                </el-dropdown-item>
                <el-dropdown-item @click="router.push('/bantuan')">
                  <el-icon><QuestionFilled /></el-icon>
                  <span>Bantuan</span>
                </el-dropdown-item>
                <el-dropdown-item divided>
                  <el-icon><SwitchButton /></el-icon>
                  <span>Ganti Organisasi</span>
                </el-dropdown-item>
                <el-dropdown-item @click="handleLogout">
                  <el-icon><ArrowRight /></el-icon>
                  <span>Keluar</span>
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </el-header>

      <el-main class="main-content" :class="{ 'standalone-main': isLoginRoute || isPublicInfoRoute }">
        <router-view v-slot="{ Component }">
          <transition name="page" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </el-main>
    </el-container>
  </el-container>
</template>

<script>
export default {
  methods: {
    getPageTitle() {
      const titles = {
        '/dashboard': 'Dashboard',
        '/conflict-checker': 'Conflict Checker',
        '/dss-panel': 'DSS Panel',
        '/legal-library': 'Legal Library',
        '/deviation-analysis': 'Deviation Analysis',
        '/civic-moderation': 'Civic Moderation',
        '/profile': 'Profil & Akun',
        '/settings': 'Pengaturan',
      }
      return titles[this.$route.path] || 'Lex-DSS'
    },
  },
}
</script>

<style scoped>
.app-container {
  height: 100vh;
  max-width: 100%;
  overflow: hidden;
}

.mobile-sidebar-drawer .el-drawer__body {
  padding: 0 !important;
}

.mobile-sidebar-drawer .sidebar {
  width: 100% !important;
  background: linear-gradient(180deg, #1e3a5f 0%, #0f2744 100%);
}

@media (max-width: 768px) {
  .app-container { height: 100dvh; }
  .header { height: 64px; padding: 0 14px; }
  .header-actions { gap: 8px; }
  .search-box { display: none; }
  .page-title-header { font-size: 16px; }
  .main-content { padding: 16px !important; }
  .page-crumb { display: none; }
}

@media (max-width: 480px) {
  .header { padding-inline: 10px; }
  .user-dropdown-trigger { padding: 4px; }
  .caret-icon, .username { display: none; }
  .main-content { padding: 12px !important; }
}

.app-body {
  min-width: 0;
  min-height: 0;
}

.sidebar-toggle {
  background: transparent;
  border: none;
  color: #6b7280;
}

.sidebar-toggle:hover {
  background: #f3f4f6;
  color: #0ea5e9;
}

.theme-toggle {
  background: transparent;
  border: none;
  color: #6b7280;
}

.theme-toggle:hover {
  background: #f3f4f6;
  color: #c9a84c;
}

.dark .theme-toggle {
  color: #94a3b8;
}

.dark .theme-toggle:hover {
  background: #334155;
  color: #fbbf24;
}

.page-crumb {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-secondary);
  margin: 0;
  letter-spacing: 0.01em;
}

.search-box {
  width: 320px;
}

.notification-btn {
  position: relative;
  width: 40px;
  height: 40px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #6b7280;
  background: transparent;
  border: none;
  cursor: pointer;
  transition: all 0.2s ease;
}

.notification-btn:hover {
  background: #f3f4f6;
  color: #0ea5e9;
}

.notification-badge {
  position: absolute;
  top: 6px;
  right: 6px;
  width: 18px;
  height: 18px;
  background: #ef4444;
  color: white;
  border-radius: 50%;
  font-size: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 600;
}

.notification-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  border-bottom: 1px solid #e5e7eb;
  font-weight: 600;
  color: #1e3a5f;
}

.notification-list {
  max-height: 300px;
  overflow-y: auto;
}

.notification-item {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 12px 16px;
}

.notification-empty {
  padding: 24px 16px;
  color: #6b7280;
  font-size: 13px;
  text-align: center;
}

.notif-dismiss {
  flex: 0 0 auto;
  margin: -4px -8px 0 0;
  color: #9ca3af;
}

.notif-dismiss:hover {
  color: #dc2626;
}

.notif-type {
  flex-shrink: 0;
  margin-top: 2px;
}

.notif-content {
  flex: 1;
  min-width: 0;
}

.notif-title {
  font-size: 13px;
  font-weight: 500;
  color: #1f2937;
  margin-bottom: 4px;
}

.notif-message {
  font-size: 12px;
  color: #6b7280;
  margin-bottom: 4px;
}

.notif-time {
  font-size: 11px;
  color: #9ca3af;
}

.user-dropdown-trigger {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  padding: 4px 8px;
  border-radius: 8px;
  transition: background 0.2s ease;
}

.user-dropdown-trigger:hover {
  background: #f3f4f6;
}

.username {
  font-size: 13px;
  font-weight: 500;
  color: #1f2937;
}

.caret-icon {
  font-size: 12px;
  color: #9ca3af;
}

.main-content {
  flex: 1;
  overflow-y: auto;
  background: var(--bg-primary);
}

.main-content.standalone-main {
  padding: 0 !important;
}

/* Page transition */
.page-enter-active,
.page-leave-active {
  transition: opacity 0.35s ease, transform 0.35s ease;
}

.page-enter-from {
  opacity: 0;
  transform: translateY(8px);
}

.page-leave-to {
  opacity: 0;
  transform: translateY(-8px);
}

/* Scrollbar */
.sidebar-scroll::-webkit-scrollbar,
.main-content::-webkit-scrollbar {
  width: 8px;
  height: 8px;
}

.sidebar-scroll::-webkit-scrollbar-track,
.main-content::-webkit-scrollbar-track {
  background: transparent;
}

.sidebar-scroll::-webkit-scrollbar-thumb,
.main-content::-webkit-scrollbar-thumb {
  background: rgba(0, 0, 0, 0.1);
  border-radius: 4px;
}

.sidebar-scroll::-webkit-scrollbar-thumb:hover,
.main-content::-webkit-scrollbar-thumb:hover {
  background: rgba(0, 0, 0, 0.2);
}
</style>
