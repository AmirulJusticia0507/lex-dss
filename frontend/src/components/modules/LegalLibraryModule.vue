<script setup>
import { ref, reactive, computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElCard, ElTable, ElTableColumn, ElInput, ElSelect, ElOption, ElButton, ElTag, ElIcon, ElTooltip, ElDropdown, ElDropdownMenu, ElDropdownItem, ElDialog, ElForm, ElFormItem, ElRadioGroup, ElRadio, ElDivider, ElEmpty, ElTabs, ElTabPane, ElStatistic, ElRow, ElCol, ElProgress, ElBadge, ElPopover, ElDrawer } from 'element-plus'
import { Search, Filter, Download, Upload, Edit, Delete, View, CopyDocument, Star, More, Document, Collection, Rank, Warning, CircleCheck, ArrowRight, Setting, FullScreen } from '@element-plus/icons-vue'
import { useLegalStore } from '@/stores'
import { showToast } from '@/utils/alerts'
import StatCard from '@/components/StatCard.vue'
import CustomPagination from '@/components/CustomPagination.vue'

const legalStore = useLegalStore()
const route = useRoute()

const articles = ref([])
const loading = ref(false)
const total = ref(0)
const loadError = ref('')
const page = ref(1)
const pageSize = ref(20)

const searchQuery = ref('')
const selectedDomain = ref('all')
const selectedHierarchy = ref('all')
const sortBy = ref('relevance')

const domains = [
  { value: 'all', label: 'Semua Domain' },
  { value: 'HTN', label: 'Hukum Tata Negara & Administrasi' },
  { value: 'PIDANA', label: 'Hukum Pidana' },
  { value: 'PERDATA', label: 'Hukum Perdata' },
]

const hierarchies = [
  { value: 'all', label: 'Semua Tingkat' },
  { value: '1', label: 'UUD 1945' },
  { value: '2', label: 'TAP MPR' },
  { value: '3', label: 'UU / PERPPU' },
  { value: '4', label: 'PP' },
  { value: '5', label: 'Perpres' },
  { value: '6', label: 'Permen' },
  { value: '7', label: 'Perda' },
]

const sortOptions = [
  { value: 'relevance', label: 'Relevansi' },
  { value: 'date_desc', label: 'Terbaru' },
  { value: 'date_asc', label: 'Terlama' },
  { value: 'hierarchy', label: 'Hierarki' },
  { value: 'title', label: 'Judul' },
]

const articleDetail = ref(null)
const detailVisible = ref(false)
const drawerVisible = ref(false)

const stats = ref({
  totalArticles: 0,
  byDomain: {},
  byHierarchy: {},
})

async function fetchArticles() {
  loading.value = true
  loadError.value = ''
  try {
    const params = {
      page: page.value,
      page_size: pageSize.value,
      search: searchQuery.value,
    }
    if (selectedDomain.value !== 'all') params.domain = selectedDomain.value
    if (selectedHierarchy.value !== 'all') params.hierarchy_id = Number(selectedHierarchy.value)
    await Promise.all([legalStore.fetchArticles(params), legalStore.fetchStats()])
    articles.value = Array.isArray(legalStore.articles) ? legalStore.articles : []
    total.value = legalStore.stats?.total_articles || articles.value.length

    if (legalStore.stats) {
      stats.value = {
        totalArticles: legalStore.stats.total_articles || 0,
        byDomain: legalStore.stats.by_domain || {},
        byHierarchy: legalStore.stats.by_hierarchy || {},
      }
    }
  } catch (error) {
    console.error('Failed to fetch articles:', error)
    articles.value = []
    total.value = 0
    loadError.value = 'Tidak dapat memuat basis data hukum. Periksa koneksi API lalu coba lagi.'
  } finally {
    loading.value = false
  }
}

function handleSearch() {
  page.value = 1
  fetchArticles()
}

function handlePageChange(newPage) {
  page.value = newPage
  fetchArticles()
}

function handlePageSizeChange(newSize) {
  pageSize.value = newSize
  page.value = 1
  fetchArticles()
}

function viewArticle(article) {
  articleDetail.value = article
  detailVisible.value = true
}

function getHierarchyLabel(rank) {
  const labels = { 1: 'UUD 1945', 2: 'TAP MPR', 3: 'UU/PERPPU', 4: 'PP', 5: 'Perpres', 6: 'Permen', 7: 'Perda' }
  return labels[rank] || (rank == null ? 'Belum dipetakan' : `Tingkat ${rank}`)
}

function getVerificationLabel(status) {
  const labels = {
    source_imported: 'Diimpor dari Lex Integrity',
    not_independently_checked: 'Isi belum dicocokkan dengan dokumen resmi',
    unverified_source: 'Sumber belum diverifikasi',
    requires_legal_review: 'Perlu tinjauan hukum',
    verified: 'Terverifikasi',
  }
  return labels[status] || status || 'Status tidak tersedia'
}

function getHierarchyClass(rank) {
  const classes = { 1: 'primary', 2: 'success', 3: 'info', 4: 'warning', 5: 'warning', 6: 'info', 7: 'danger' }
  return classes[rank] || 'info'
}

function getDomainClass(domain) {
  if (domain?.toUpperCase() === 'JUDICIARY') return 'primary'
  const classes = { HTN: 'primary', PIDANA: 'danger', PERDATA: 'success' }
  return classes[domain] || 'info'
}

function getDomainLabel(domain) {
  if (!domain) return 'Umum'
  return domain.toUpperCase() === 'JUDICIARY' ? 'Yudisial' : domain
}

function formatDate(dateString) {
  if (!dateString) return '-'
  return new Date(dateString).toLocaleDateString('id-ID', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  })
}

function copyArticleContent(content) {
  navigator.clipboard.writeText(content)
  showToast('success', 'Teks disalin ke clipboard')
}

function exportArticle(article) {
  const content = `# ${article.document_title} - ${article.article_number}

**Domain:** ${article.domain}
**Hierarki:** ${getHierarchyLabel(article.hierarchy_rank)}
**ID:** ${article.id}
${article.meta_data?.source_url ? `\n**Sumber:** ${article.meta_data.source_url}` : ''}
${article.meta_data?.verification_status ? `\n**Status sumber:** ${getVerificationLabel(article.meta_data.verification_status)}` : ''}
${article.meta_data?.content_verification_status ? `\n**Pemeriksaan isi:** ${getVerificationLabel(article.meta_data.content_verification_status)}` : ''}

---

${article.content}

---

*Source: Lex-DSS Legal Library*`
  const blob = new Blob([content], { type: 'text/markdown' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${article.document_title}_${article.article_number}.md`
  a.click()
  URL.revokeObjectURL(url)
}

onMounted(() => {
  if (typeof route.query.search === 'string') searchQuery.value = route.query.search
  fetchArticles()
})

watch(() => route.query.search, (query) => {
  const nextQuery = typeof query === 'string' ? query : ''
  if (nextQuery === searchQuery.value) return
  searchQuery.value = nextQuery
  handleSearch()
})
</script>

<template>
  <div class="legal-library-view mx-auto w-full max-w-[1600px] space-y-6">
    <div class="page-header legal-library-header rounded-2xl border border-slate-200/80 bg-white px-6 py-5 shadow-sm">
      <div>
        <h1 class="page-title">Legal Library</h1>
        <p class="page-subtitle">Basis data pasal hukum Indonesia dengan pencarian semantik & vektorisasi</p>
      </div>
      <el-button type="primary" @click="fetchArticles"><el-icon><Refresh /></el-icon> Refresh</el-button>
    </div>

    <el-row :gutter="20" class="stats-row">
      <el-col :xs="24" :sm="12" :md="8" :lg="6">
        <StatCard label="Total Pasal" :value="stats.totalArticles" :icon="Document" accent="primary" hint="Pasal dalam korpus hukum" />
      </el-col>
      <el-col :xs="24" :sm="12" :md="8" :lg="6">
        <StatCard label="Hukum Tata Negara" :value="stats.byDomain.HTN || 0" :icon="Rank" accent="info" />
      </el-col>
      <el-col :xs="24" :sm="12" :md="8" :lg="6">
        <StatCard label="Hukum Pidana" :value="stats.byDomain.PIDANA || 0" :icon="Warning" accent="danger" />
      </el-col>
      <el-col :xs="24" :sm="12" :md="8" :lg="6">
        <StatCard label="Hukum Perdata" :value="stats.byDomain.PERDATA || 0" :icon="CircleCheck" accent="success" />
      </el-col>
    </el-row>

    <el-card class="card">
      <template #header>
        <div class="card-header">
          <div class="legal-filters">
            <el-input
              v-model="searchQuery"
              class="filter-search"
              placeholder="Cari pasal, UU, atau kata kunci..."
              size="small"
              prefix-icon="Search"
              clearable
              @keyup.enter="handleSearch"
            />
            <el-select v-model="selectedDomain" placeholder="Domain" size="small" clearable>
              <el-option v-for="d in domains" :key="d.value" :label="d.label" :value="d.value" />
            </el-select>
            <el-select v-model="selectedHierarchy" placeholder="Hierarki" size="small" clearable>
              <el-option v-for="h in hierarchies" :key="h.value" :label="h.label" :value="h.value" />
            </el-select>
            <el-select v-model="sortBy" placeholder="Urutkan" size="small">
              <el-option v-for="s in sortOptions" :key="s.value" :label="s.label" :value="s.value" />
            </el-select>
            <el-button size="small" @click="handleSearch"><el-icon><Search /></el-icon><span>Cari</span></el-button>
          </div>
        </div>
      </template>

      <el-table
        v-loading="loading"
        :data="Array.isArray(articles) ? articles : []"
        border
        stripe
        style="width: 100%"
        row-key="id"
        @row-click="viewArticle"
        highlight-current-row
      >
        <el-table-column type="index" width="50" label="#" />
        <el-table-column prop="document_title" label="Dokumen" min-width="180">
          <template #default="scope">
            <div style="font-weight: 500;">{{ scope.row.document_title }}</div>
            <div style="font-size: 12px; color: #9ca3af;">{{ scope.row.article_number }}</div>
          </template>
        </el-table-column>
        <el-table-column prop="domain" label="Domain" width="120">
          <template #default="scope">
            <el-tag :type="getDomainClass(scope.row.domain)" effect="plain" size="small">{{ getDomainLabel(scope.row.domain) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="hierarchy_rank" label="Hierarki" width="140">
          <template #default="scope">
            <el-tag :type="getHierarchyClass(scope.row.hierarchy_rank)" effect="plain" size="small">{{ getHierarchyLabel(scope.row.hierarchy_rank) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="Konten" min-width="300" show-overflow-tooltip>
          <template #default="scope">
            {{ scope.row.content?.substring(0, 150) }}{{ scope.row.content?.length > 150 ? '...' : '' }}
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="Dibuat" width="140">
          <template #default="scope">{{ formatDate(scope.row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="Aksi" width="140" fixed="right">
          <template #default="scope">
            <el-dropdown trigger="click">
              <el-button size="small" circle><el-icon><More /></el-icon></el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item @click.prevent="viewArticle(scope.row)"><el-icon><View /></el-icon> Lihat Detail</el-dropdown-item>
                  <el-dropdown-item @click.prevent="copyArticleContent(scope.row.content)"><el-icon><CopyDocument /></el-icon> Salin Teks</el-dropdown-item>
                  <el-dropdown-item @click.prevent="exportArticle(scope.row)"><el-icon><Download /></el-icon> Export MD</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </template>
        </el-table-column>
      </el-table>

      <el-alert v-if="loadError" :title="loadError" type="error" show-icon :closable="false" class="mt-4" />

      <CustomPagination
        v-if="total > 0"
        :current-page="page"
        :page-size="pageSize"
        :total="total"
        :page-sizes="[10, 20, 50, 100]"
        @update:current-page="handlePageChange"
        @update:page-size="handlePageSizeChange"
      />
    </el-card>

    <el-dialog v-model="detailVisible" :title="articleDetail?.document_title" width="800px" destroy-on-close>
      <div v-if="articleDetail" class="article-detail">
        <div class="detail-header">
          <div class="detail-meta">
            <el-tag :type="getDomainClass(articleDetail.domain)" effect="plain">{{ articleDetail.domain }}</el-tag>
            <el-tag :type="getHierarchyClass(articleDetail.hierarchy_rank)" effect="plain">{{ getHierarchyLabel(articleDetail.hierarchy_rank) }}</el-tag>
            <span style="font-size: 12px; color: #9ca3af;">ID: {{ articleDetail.id }}</span>
          </div>
          <div class="detail-actions">
            <el-button size="small" @click="copyArticleContent(articleDetail.content)"><el-icon><CopyDocument /></el-icon> Salin</el-button>
            <el-button size="small" @click="exportArticle(articleDetail)"><el-icon><Download /></el-icon> Export</el-button>
          </div>
        </div>
        <el-divider />
        <div class="detail-content">
          <h3 style="font-family: 'Merriweather', serif; color: #1e3a5f; margin-bottom: 16px;">{{ articleDetail.article_number }}</h3>
          <div class="legal-text" style="font-family: 'Merriweather', serif; font-size: 15px; line-height: 1.9; color: #374151; white-space: pre-wrap;">{{ articleDetail.content }}</div>
          <el-divider v-if="articleDetail.meta_data?.source_url || articleDetail.meta_data?.verification_status || articleDetail.meta_data?.content_verification_status" />
          <section v-if="articleDetail.meta_data?.source_url || articleDetail.meta_data?.verification_status || articleDetail.meta_data?.content_verification_status" class="source-provenance">
            <strong>Asal dan status teks</strong>
            <p v-if="articleDetail.meta_data?.source">Sumber: {{ articleDetail.meta_data.source === 'lex-integrity' ? 'Lex Integrity' : articleDetail.meta_data.source }}</p>
            <p v-if="articleDetail.meta_data?.verification_status">Status sumber: {{ getVerificationLabel(articleDetail.meta_data.verification_status) }}</p>
            <p v-if="articleDetail.meta_data?.content_verification_status">Pemeriksaan isi: {{ getVerificationLabel(articleDetail.meta_data.content_verification_status) }}</p>
            <a v-if="articleDetail.meta_data?.source_url" :href="articleDetail.meta_data.source_url" target="_blank" rel="noopener noreferrer">Buka dokumen sumber resmi</a>
          </section>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<style scoped>
.legal-text {
  background: #fafafa;
  padding: 20px;
  border-radius: 8px;
  border: 1px solid #e5e7eb;
}
.legal-library-header {
  align-items: center;
  flex-wrap: nowrap;
  min-height: 112px;
  padding-top: 20px;
  padding-bottom: 20px;
}
.legal-library-header > div { min-width: 0; }
.legal-library-header .page-title { margin: 0; }
.legal-library-header .el-button { flex: 0 0 auto; }
.stats-row { row-gap: 14px; }
.stats-row :deep(.el-col) { display: flex; }
.stats-row :deep(.stat-card) { min-height: 140px; padding: 18px; }
.legal-filters {
  display: grid;
  grid-template-columns: minmax(180px, 1.5fr) minmax(140px, 1fr) minmax(130px, 1fr) minmax(120px, 1fr) auto;
  align-items: center;
  gap: 10px;
  width: 100%;
}
.legal-filters > * { min-width: 0; width: 100%; }
.legal-filters .el-button { width: auto; }
.source-provenance { color: #475569; font-size: 13px; line-height: 1.6; }
.source-provenance p { margin: 4px 0; }
.source-provenance a { color: #0369a1; text-decoration: underline; }

@media (max-width: 900px) {
  .legal-library-header { flex-wrap: wrap; }
  .legal-filters { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .legal-filters .filter-search { grid-column: 1 / -1; }
}

@media (max-width: 540px) {
  .legal-filters { grid-template-columns: 1fr; }
  .legal-filters .filter-search { grid-column: auto; }
}
</style>
