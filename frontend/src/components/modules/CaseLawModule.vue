<script setup>
import { ref, onMounted } from 'vue'
import { ElCard, ElInput, ElSelect, ElOption, ElButton, ElTag, ElTable, ElTableColumn, ElEmpty, ElDialog, ElDivider, ElRow, ElCol, ElStatistic, ElMessage } from 'element-plus'
import { Search, Document, Collection, Rank, DataAnalysis, Warning, CircleCheck } from '@element-plus/icons-vue'
import CustomPagination from '@/components/CustomPagination.vue'
import api from '@/api'

const cases = ref([])
const loading = ref(false)
const total = ref(0)
const loadError = ref('')
const page = ref(1)
const pageSize = ref(20)
const searchQuery = ref('')
const selectedCourt = ref('')
const selectedType = ref('')
const sourceMode = ref('local')
const sippCourtCode = ref('')
const sippHasMore = ref(false)

const courts = [
  { value: '', label: 'Semua Pengadilan' },
  { value: 'Mahkamah Agung', label: 'Mahkamah Agung' },
  { value: 'Pengadilan Negeri', label: 'Pengadilan Negeri' },
  { value: 'Pengadilan Tinggi', label: 'Pengadilan Tinggi' },
  { value: 'Pengadilan Tata Usaha Negara', label: 'PTUN' },
  { value: 'Pengadilan Pajak', label: 'Pengadilan Pajak' },
  { value: 'Pengadilan Militer', label: 'Pengadilan Militer' },
  { value: 'Pengadilan Agama', label: 'Pengadilan Agama' },
]

const caseTypes = [
  { value: '', label: 'Semua Jenis' },
  { value: 'pidana', label: 'Pidana' },
  { value: 'perdata', label: 'Perdata' },
  { value: 'tata_usaha_negara', label: 'Tata Usaha Negara' },
  { value: 'pajak', label: 'Pajak' },
  { value: 'agama', label: 'Agama' },
  { value: 'militer', label: 'Militer' },
]

const stats = ref({
  totalCases: 0,
  byCourt: [],
  byType: [],
})

const selectedCase = ref(null)
const detailVisible = ref(false)

async function fetchCases() {
  sourceMode.value = 'local'
  loading.value = true
  loadError.value = ''
  try {
    const params = new URLSearchParams({
      page: page.value,
      page_size: pageSize.value,
    })
    if (searchQuery.value) params.append('search', searchQuery.value)
    if (selectedCourt.value) params.append('court_name', selectedCourt.value)
    if (selectedType.value) params.append('case_type', selectedType.value)

    const { data } = await api.get(`/case-law/?${params}`)
    cases.value = data.items || []
    total.value = data.pagination?.total || 0
    try {
      const { data: summary } = await api.get('/case-law/stats/summary')
      stats.value = {
        totalCases: summary.total_cases || 0,
        byCourt: summary.by_court || [],
        byType: summary.by_type || [],
      }
    } catch (statsError) {
      console.warn('Failed to fetch case law statistics:', statsError)
    }
  } catch (error) {
    console.error('Failed to fetch cases:', error)
    cases.value = []
    total.value = 0
    stats.value = { totalCases: 0, byCourt: [], byType: [] }
    loadError.value = 'Tidak dapat memuat data putusan. Periksa koneksi API lalu coba lagi.'
  } finally {
    loading.value = false
  }
}

async function searchSippCases(nextPage = 1) {
  if (!sippCourtCode.value.trim()) {
    ElMessage.warning('Masukkan kode pengadilan SIPP, misalnya pn-surabayakota')
    return
  }
  sourceMode.value = 'sipp'
  loading.value = true
  loadError.value = ''
  page.value = nextPage
  try {
    const params = new URLSearchParams({ court: sippCourtCode.value.trim(), page: String(nextPage) })
    if (searchQuery.value.trim()) params.set('query', searchQuery.value.trim())
    const { data } = await api.get(`/case-law/sipp/search?${params}`)
    cases.value = data.items || []
    total.value = cases.value.length
    sippHasMore.value = Boolean(data.pagination?.has_more)
  } catch (error) {
    cases.value = []
    total.value = 0
    sippHasMore.value = false
    const detail = error.response?.data?.detail
    loadError.value = detail || 'Pencarian SIPP gagal. Coba lagi nanti.'
  } finally {
    loading.value = false
  }
}

function handleSearch() {
  page.value = 1
  fetchCases()
}

function handlePageChange(newPage) {
  page.value = newPage
  fetchCases()
}

function handlePageSizeChange(newSize) {
  pageSize.value = newSize
  page.value = 1
  fetchCases()
}

function viewCase(item) {
  selectedCase.value = item
  detailVisible.value = true
}

function getCaseTypeLabel(type) {
  const labels = {
    pidana: 'Pidana',
    perdata: 'Perdata',
    tata_usaha_negara: 'Tata Usaha Negara',
    pajak: 'Pajak',
    agama: 'Agama',
    militer: 'Militer',
  }
  return labels[type] || type
}

function getCaseTypeClass(type) {
  const classes = {
    pidana: 'danger',
    perdata: 'success',
    tata_usaha_negara: 'warning',
    pajak: 'info',
    agama: 'primary',
    militer: 'danger',
  }
  return classes[type] || 'info'
}

function formatDate(dateString) {
  if (!dateString) return '-'
  return new Date(dateString).toLocaleDateString('id-ID', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  })
}

onMounted(() => {
  fetchCases()
})
</script>

<template>
  <div class="case-law-view mx-auto w-full max-w-[1600px] space-y-6">
    <div class="page-header rounded-2xl border border-slate-200/80 bg-white px-6 py-5 shadow-sm">
      <div>
        <p class="mb-1 text-xs font-semibold uppercase tracking-[0.16em] text-sky-700">Lex-DSS · Yurisprudensi</p>
        <h1 class="page-title">Case Law Search</h1>
        <p class="page-subtitle">Pencarian putusan pengadilan dan yurisprudensi Indonesia</p>
      </div>
      <el-button type="primary" @click="fetchCases" :loading="loading">
        <el-icon><Search /></el-icon>
        Refresh
      </el-button>
    </div>

    <el-row :gutter="20" class="stats-row">
      <el-col :xs="24" :sm="12" :lg="6">
        <el-card class="card">
          <el-statistic title="Total Putusan" :value="total">
            <template #prefix><el-icon><Document /></el-icon></template>
          </el-statistic>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :lg="6">
        <el-card class="card">
          <el-statistic title="Pengadilan Negeri" :value="stats.byCourt.find(c => c.name === 'Pengadilan Negeri')?.count || 0">
            <template #prefix><el-icon><Rank /></el-icon></template>
          </el-statistic>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :lg="6">
        <el-card class="card">
          <el-statistic title="Pengadilan Tinggi" :value="stats.byCourt.find(c => c.name === 'Pengadilan Tinggi')?.count || 0">
            <template #prefix><el-icon><Collection /></el-icon></template>
          </el-statistic>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :lg="6">
        <el-card class="card">
          <el-statistic title="PTUN" :value="stats.byCourt.find(c => c.name === 'Pengadilan Tata Usaha Negara')?.count || 0">
            <template #prefix><el-icon><DataAnalysis /></el-icon></template>
          </el-statistic>
        </el-card>
      </el-col>
    </el-row>

    <el-card class="card">
      <template #header>
        <div class="card-header">
          <div style="display: flex; gap: 12px; flex-wrap: wrap; align-items: center;">
            <el-input
              v-model="searchQuery"
              placeholder="Cari nomor perkara, judul, atau ringkasan..."
              size="small"
              prefix-icon="Search"
              clearable
              @keyup.enter="handleSearch"
              style="width: 300px;"
            />
            <el-select v-model="selectedCourt" placeholder="Pengadilan" size="small" style="width: 200px;" clearable>
              <el-option v-for="c in courts" :key="c.value" :label="c.label" :value="c.value" />
            </el-select>
            <el-select v-model="selectedType" placeholder="Jenis Perkara" size="small" style="width: 180px;" clearable>
              <el-option v-for="t in caseTypes" :key="t.value" :label="t.label" :value="t.value" />
            </el-select>
            <el-button size="small" @click="handleSearch">
              <el-icon><Search /></el-icon>
              Cari
            </el-button>
            <el-input
              v-model="sippCourtCode"
              placeholder="Kode SIPP (pn-surabayakota)"
              size="small"
              style="width: 230px;"
              @keyup.enter="searchSippCases(1)"
            />
            <el-button size="small" type="success" :loading="loading" @click="searchSippCases(1)">
              Cari di SIPP
            </el-button>
          </div>
        </div>
      </template>

      <el-alert
        v-if="sourceMode === 'sipp'"
        title="Hasil langsung dari SIPP melalui RuangAPI. Data ini metadata perkara; tanggal yang tersedia adalah tanggal daftar, bukan tanggal putusan."
        type="info"
        show-icon
        :closable="false"
        class="mb-4"
      />

      <el-table
        v-loading="loading"
        :data="cases"
        border
        stripe
        style="width: 100%"
        :row-style="{ cursor: 'pointer' }"
        @row-click="viewCase"
      >
        <el-table-column prop="case_number" label="Nomor Perkara" min-width="200" />
        <el-table-column prop="case_title" label="Judul" min-width="250" show-overflow-tooltip />
        <el-table-column prop="court_name" label="Pengadilan" width="180" />
        <el-table-column prop="case_type" label="Jenis" width="150">
          <template #default="scope">
            <el-tag :type="getCaseTypeClass(scope.row.case_type)" effect="plain" size="small">
              {{ getCaseTypeLabel(scope.row.case_type) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="verdict_date" :label="sourceMode === 'sipp' ? 'Tanggal Daftar' : 'Tanggal Putusan'" width="140">
          <template #default="scope">{{ formatDate(sourceMode === 'sipp' ? scope.row.register_date : scope.row.verdict_date) }}</template>
        </el-table-column>
        <el-table-column prop="judge_name" label="Hakim" width="180" />
      </el-table>

      <el-alert v-if="loadError" :title="loadError" type="error" show-icon :closable="false" class="mt-4" />

      <div v-if="cases.length === 0 && !loading" style="padding: 40px 0; text-align: center;">
        <el-empty description="Tidak ada data putusan" />
      </div>

      <CustomPagination
        v-if="total > 0 && sourceMode === 'local'"
        :current-page="page"
        :page-size="pageSize"
        :total="total"
        :page-sizes="[10, 20, 50, 100]"
        @update:current-page="handlePageChange"
        @update:page-size="handlePageSizeChange"
      />
      <div v-if="sourceMode === 'sipp' && cases.length" class="sipp-pagination">
        <span>Halaman {{ page }} · {{ cases.length }} perkara</span>
        <el-button size="small" :disabled="page <= 1 || loading" @click="searchSippCases(page - 1)">Sebelumnya</el-button>
        <el-button size="small" type="primary" :disabled="!sippHasMore || loading" @click="searchSippCases(page + 1)">Berikutnya</el-button>
      </div>
    </el-card>

    <el-dialog v-model="detailVisible" :title="selectedCase?.case_title" width="800px" destroy-on-close>
      <div v-if="selectedCase" class="case-detail">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="Nomor Perkara">{{ selectedCase.case_number }}</el-descriptions-item>
          <el-descriptions-item label="Pengadilan">{{ selectedCase.court_name }}</el-descriptions-item>
          <el-descriptions-item label="Jenis Perkara">{{ getCaseTypeLabel(selectedCase.case_type) }}</el-descriptions-item>
          <el-descriptions-item :label="sourceMode === 'sipp' ? 'Tanggal Daftar' : 'Tanggal Putusan'">{{ formatDate(sourceMode === 'sipp' ? selectedCase.register_date : selectedCase.verdict_date) }}</el-descriptions-item>
          <el-descriptions-item label="Hakim">{{ selectedCase.judge_name }}</el-descriptions-item>
        </el-descriptions>

        <el-divider />

        <h4 style="margin-bottom: 12px;">Ringkasan</h4>
        <p style="color: #4b5563; line-height: 1.7;">{{ selectedCase.summary }}</p>
        <p v-if="selectedCase.source" class="case-source-label">Sumber: {{ selectedCase.source }}</p>

        <template v-if="selectedCase.legal_articles?.length">
          <el-divider />
          <h4 style="margin-bottom: 12px;">Dasar Hukum</h4>
          <div style="display: flex; gap: 8px; flex-wrap: wrap;">
            <el-tag v-for="article in selectedCase.legal_articles" :key="article" type="info" effect="plain">
              {{ article }}
            </el-tag>
          </div>
        </template>

        <el-divider v-if="selectedCase.source_url" />
        <p v-if="selectedCase.source_url"><strong>Sumber putusan:</strong> <a :href="selectedCase.source_url" target="_blank" rel="noopener noreferrer">Buka dokumen sumber</a></p>
      </div>
    </el-dialog>
  </div>
</template>

<style scoped>
.case-law-view {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.stats-row {
  margin-bottom: 0 !important;
}

.case-detail {
  padding: 0 8px;
}

.sipp-pagination {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: 8px;
  margin-top: 16px;
}

.sipp-pagination span,
.case-source-label {
  color: #64748b;
  font-size: 13px;
}
</style>
