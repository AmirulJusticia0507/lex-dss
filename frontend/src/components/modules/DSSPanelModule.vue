<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElCard, ElForm, ElFormItem, ElInput, ElSelect, ElOption, ElButton, ElRadioGroup, ElRadio, ElTable, ElTableColumn, ElTag, ElDivider, ElTabs, ElTabPane, ElAlert, ElDescriptions, ElDescriptionsItem, ElIcon, ElTooltip, ElDrawer, ElScrollbar, ElProgress, ElStatistic, ElRow, ElCol, ElSwitch, ElDatePicker, ElTimePicker, ElSlider, ElCollapse, ElCollapseItem, ElMessage, ElMessageBox, ElDialog } from 'element-plus'
import { DataAnalysis, Cpu, Rank, Document, Warning, CircleCheck, ArrowRight, Download, Upload, Refresh, Setting, TrendCharts, Search, Filter, Clock, Star, Share, More, Edit, Delete, View, CopyDocument, FullScreen } from '@element-plus/icons-vue'
import { useDSSStore, useLegalStore, useUIStore } from '@/stores'
import { dssApi } from '@/api'
import LegalOpinionPanel from '@/components/LegalOpinionPanel.vue'
import RiskScoreCard from '@/components/RiskScoreCard.vue'

const dssStore = useDSSStore()
const uiStore = useUIStore()
const legalStore = useLegalStore()

const activeTab = ref('generate')
const generationFormComponent = ref(null)
const generating = ref(false)
const currentOpinion = ref(null)
const currentRisk = ref(null)
const priorConflictAnalysis = ref(null)
const history = ref([])
const historyLoading = ref(false)
const historyDetail = ref(null)
const historyDetailVisible = ref(false)
const historyDetailLoading = ref(false)
const historyDetailOpinion = computed(() =>
  historyDetail.value?.meta_data?.legal_opinion || historyDetail.value?.meta_data?.ai_recommendation || null
)
const historyDetailConflicts = computed(() => historyDetail.value?.meta_data?.conflicts || [])
const historyDetailReferences = computed(() =>
  historyDetail.value?.meta_data?.references || historyDetailOpinion.value?.references || []
)

const generationForm = reactive({
  draftText: '',
  analysisType: 'comprehensive',
  domain: 'all',
  jurisdiction: 'indonesia',
  includeRiskAssessment: true,
  includeRecommendations: true,
  includeCitations: true,
  confidenceThreshold: 0.7,
  maxReferences: 10,
  language: 'id',
})

const analysisTypes = [
  { value: 'comprehensive', label: 'Komprehensif', desc: 'Full legal opinion dengan risk assessment & rekomendasi' },
  { value: 'risk-only', label: 'Risk Assessment Only', desc: 'Hanya perhitungan risk score & faktor risiko' },
  { value: 'opinion-only', label: 'Legal Opinion Only', desc: 'Hanya legal opinion & ratio decidendi' },
  { value: 'comparative', label: 'Comparative Analysis', desc: 'Perbandingan draf dengan multiple referensi' },
]

const domains = [
  { value: 'all', label: 'Semua Domain' },
  { value: 'HTN', label: 'Hukum Tata Negara & Administrasi' },
  { value: 'PIDANA', label: 'Hukum Pidana' },
  { value: 'PERDATA', label: 'Hukum Perdata' },
]

const sampleDrafts = {
  ht: `PERATURAN DAERAH PROVINSI JAWA BARAT
NOMOR 12 TAHUN 2024
TENTANG RETRIBUSI DAERAH

Pasal 1
Dalam Peraturan Daerah ini yang dimaksud dengan:
1. Retribusi Daerah adalah pembayaran yang wajib dibayarkan oleh orang atau badan atas pelayanan khusus yang diberikan oleh Pemerintah Daerah.

Pasal 8
(1) Besaran retribusi pelayanan kesehatan rumah sakit daerah ditetapkan:
a. Kelas I: Rp500.000 per hari
b. Kelas II: Rp300.000 per hari
c. Kelas III: Rp150.000 per hari

Pasal 15
(1) Wajib bayar yang tidak membayar retribusi tepat waktu dikenai sanksi administratif berupa denda 2% per bulan.
(2) Pengelola layanan yang tidak memberikan pelayanan sesuai standar dipidana kurangan 6 bulan.`,

  criminal: `DRAFT PERATURAN DAERAH TENTANG KETERTIBAN UMUM

Pasal 10
Setiap orang dilarang:
a. Membuang sampah di tempat yang tidak disediakan;
b. Mencoret-coret dinding bangunan umum;
c. Berkendara tanpa helm standar SNI.

Pasal 25
Pelanggaran ketentuan Pasal 10 huruf a dipidana dengan pidana kurangan 3 bulan atau denda Rp5.000.000.
Pelanggaran ketentuan Pasal 10 huruf b dipidana dengan pidana kurangan 6 bulan atau denda Rp10.000.000.
Pelanggaran ketentuan Pasal 10 huruf c dipidana dengan pidana kurangan 1 tahun atau denda Rp25.000.000.`,

  civil: `PERJANJIAN KERJASAMA OPERASIONAL (PKO)
ANTARA PT. INFRASTRUKTUR NUSANTARA DENGAN CV. BANGUNAN JAYA

Pasal 2 - Ruang Lingkup
Pihak Kedua melakukan konstruksi jalan tol segmen 3A sepanjang 15 km.

Pasal 7 - Force Majeure
Kecuali bencana alam, kedua pihak tidak dibebaskan dari kewajiban. Pandemi, kebijakan pemerintah, dan demonstrations tidak termasuk force majeure.

Pasal 11 - Wanprestasi
Apabila Pihak Kedua terlambat menyelesaikan pekerjaan, dikenakan denda 0.1% per hari keterlambatan dari total nilai kontrak tanpa batas maksimum.

Pasal 14 - Putusan Akhir
Segala perselisihan diselesaikan melalui Pengadilan Negeri Jakarta Pusat. Keputusan hakim bersifat final dan binding, tidak dapat dibanding atau dikasasi.`
}

async function handleGenerate() {
  const form = generationFormComponent.value
  if (!form) return

  form.validate(async (valid) => {
    if (!valid) return

    generating.value = true
    try {
      const opinion = await dssStore.getLegalOpinion({
        draft_text: generationForm.draftText.trim(),
        analysis_type: generationForm.analysisType,
        domain: generationForm.domain === 'all' ? null : generationForm.domain,
        jurisdiction: generationForm.jurisdiction,
        include_risk_assessment: generationForm.includeRiskAssessment,
        include_recommendations: generationForm.includeRecommendations,
        include_citations: generationForm.includeCitations,
        confidence_threshold: generationForm.confidenceThreshold,
        max_references: generationForm.maxReferences,
        language: generationForm.language,
        conflict_context: priorConflictAnalysis.value ? {
          analysis_id: priorConflictAnalysis.value.analysisId,
          conflicts: priorConflictAnalysis.value.conflicts,
          references: priorConflictAnalysis.value.references,
          risk_assessment: priorConflictAnalysis.value.riskAssessment,
        } : null,
      })
      currentOpinion.value = opinion
      currentRisk.value = opinion.risk_assessment
      dssStore.legalOpinion = opinion
      dssStore.riskAssessment = opinion.risk_assessment
      dssStore.recommendations = opinion.recommendations || []
      activeTab.value = 'result'
      const draftLabel = generationForm.draftText.trim().split('\n').find(Boolean)?.slice(0, 100) || 'Draf tanpa judul'
      uiStore.addNotification({
        title: 'Legal Opinion selesai',
        message: `Rekomendasi untuk ${draftLabel} sudah siap`,
        type: 'success',
      })
    } catch (error) {
      console.error('Generation failed:', error)
      ElMessage.error(error.response?.data?.detail || 'Legal Opinion gagal dibuat. Coba lagi setelah koneksi backend tersedia.')
    } finally {
      generating.value = false
    }
  })
}

function generateMockOpinion(text, type) {
  const opinion = {
    summary: 'Draf Perda Retribusi Daerah mengandung kontradiksi dengan hierarki perundang-undangan. Pasal 15 ayat (2) mengatur pidana kurangan yang dilarang oleh Pasal 7 UU No. 12/2011 untuk Peraturan Daerah. Disarankan revisi sanksi ke administratif/denda.',
    risk_level: 'HIGH',
    confidence_score: 0.91,
    legal_basis: [
      { id: 1, article_reference: 'Pasal 7 UU No. 12/2011', explanation: 'Peraturan Daerah tidak boleh mengatur pidana penjara/kurungan, hanya pidana denda maksimal Rp50.000.000' },
      { id: 2, article_reference: 'Pasal 18 UUD 1945', explanation: 'Otonomi daerah tidak melampaui kewenangan yang diatur undang-undang' },
      { id: 3, article_reference: 'Pasal 1337 KUHPerdata', explanation: 'Klausula yang bertentangan dengan ketertiban umum/kesusilaan batal demi hukum' },
      { id: 4, article_reference: 'Pasal 1 ayat 1 KUHP', explanation: 'Asas legalitas: tidak ada pidana tanpa undang-undang (nullum crimen sine lege)' },
    ],
    ratio_decidendi: `Berdasarkan analisis Lex Integrity Engine:

1. LEX SUPERIOR VIOLATION: Pasal 15 ayat (2) Perda mengancam "pidana kurangan 6 bulan" bagi pengelola layanan. Pasal 7 UU No. 12/2011 secara tegas melarang Peraturan Daerah mengatur pidana penjara dan pidana kurungan. Hanya pidana denda yang diperbolehkan (maksimal Rp50.000.000).

2. ASAS LEGALITAS: Penetapan pidana kurangan oleh Perda melanggar asas legalitas (Pasal 1 ayat 1 KUHP / Pasal 1 ayat 1 KUHP Baru UU No. 1/2023) karena pidana hanya dapat ditetapkan oleh Undang-Undang.

3. KETERTIBAN UMUM: Klausula "pandemi, kebijakan pemerintah, demonstrasi tidak termasuk force majeure" (Pasal 7 PKO sample) bermasalah karena mengontrakkan risiko yang di luar kendali pihak dan bertentangan dengan ketertiban umum (Pasal 1337 KUHPerdata).

4. DENDA TANPA BATAS MAKSIMUM: Denda 0.1% per hari tanpa batas maksimum (Pasal 11 PKO) tidak proporsional dan dapat dikategorikan sebagai klausula lek (onrechtmatige voorwaarde).

Kesimpulan: Draf memerlukan revisi substansial sebelum dapat disahkan.`,
    recommendations: [
      'REVISI WAJIB: Hapus pidana kurangan pada Pasal 15 ayat (2), ganti dengan sanksi administratif (denda administratif, pencabutan izin, atau penutupan sementara)',
      'SESUAIKAN DENDA: Batasi denda retribusi maksimal Rp50.000.000 sesuai Pasal 7 UU No. 12/2011',
      'REVISI FORCE MAJEURE: Tambahkan pandemi, kebijakan pemerintah, dan situasi darurat sebagai force majeure',
      'BATASI DENDA KETERLAMBATAN: Tambahkan cap maksimal denda (misal 10% nilai kontrak) agar tidak lek',
      'KLAUSULA PENYELESAIAN: Tambahkan mediasi/arbitrase sebelum pengadilan, hapus klausula "final dan binding tidak dapat dikasasi"',
      'KONSULTASI: Koordinasi dengan Kemenkumham RI dan DPRD Provinsi sebelum plenary',
    ],
  }

  const risk = {
    score: 82,
    level: 'TINGGI',
    factors: [
      { id: 1, title: 'Pelanggaran Hierarki Perundangan (Lex Superior)', description: 'Perda mengatur pidana kurangan - dilarang UU No. 12/2011', severity: 'HIGH' },
      { id: 2, title: 'Pelanggaran Asas Legalitas', description: 'Pidana hanya boleh diatur Undang-Undang (Pasal 1 KUHP)', severity: 'HIGH' },
      { id: 3, title: 'Klausula Force Majeure Tidak Adil', description: 'Mengecualikan risiko sistemik (pandemi, kebijakan pemerintah)', severity: 'MEDIUM' },
      { id: 4, title: 'Denda Tanpa Batas Maksimum (Unconscionable)', description: 'Denda 0.1%/hari tanpa cap - berpotensi lek', severity: 'MEDIUM' },
      { id: 5, title: 'Klausula Final Binding Tanpa Kasasi', description: 'Mencabut hak konstitusional banding/kasasi', severity: 'HIGH' },
      { id: 6, title: 'Retribusi Tanpa Dasar Biaya', description: 'Besaran retribusi tidak merujuk analisis biaya pelayanan', severity: 'LOW' },
    ],
    mitigation: [
      'Revisi Pasal 15: Hapus pidana kurangan, gunakan sanksi administratif bertingkat',
      'Tambahkan analisis biaya pelayanan (Cost Recovery Analysis) untuk retribusi',
      'Perbaiki klausula force majeure sesuai standar internasional (ICC)',
      'Batasi denda keterlambatan maksimal 10% nilai kontrak',
      'Hapus klausula anti-kasasi, gunakan klausula arbitrase BANI/ICC',
      'Lakukan Regulatory Impact Assessment (RIA) sebelum sidang plenary',
    ],
  }

  const recommendations = [
    { id: 1, title: 'Immediate Action Required', items: ['Hapus pidana kurangan Pasal 15(2)', 'Batasi denda retribusi'] },
    { id: 2, title: 'Contractual Revisions', items: ['Perbaiki force majeure', 'Batasi denda keterlambatan', 'Tambahkan mediasi'] },
    { id: 3, title: 'Process Compliance', items: ['RIA wajib', 'Konsultasi Kemenkumham', 'Harmonisasi akademik'] },
  ]

  return { opinion, risk, recommendations }
}

async function loadHistory() {
  historyLoading.value = true
  try {
    await dssStore.fetchHistory({ page: 1, page_size: 100 })
    history.value = dssStore.history.map((item) => ({
      ...item,
      riskScore: item.risk_score,
      riskLevel: item.risk_level,
    }))
  } catch (error) {
    console.error('Failed to load history:', error)
    ElMessage.error(error.response?.data?.detail || 'Riwayat analisis gagal dimuat.')
  } finally {
    historyLoading.value = false
  }
}

const sampleOptions = [
  { key: 'ht', label: 'Perda', icon: Document },
  { key: 'criminal', label: 'Pidana', icon: Warning },
  { key: 'civil', label: 'Perdata', icon: Rank },
]

const draftChars = computed(() => generationForm.draftText.trim().length)
const draftWords = computed(() =>
  generationForm.draftText.trim() ? generationForm.draftText.trim().split(/\s+/).length : 0
)
const draftTooShort = computed(() => draftChars.value > 0 && draftChars.value < 50)
const canGenerate = computed(() => draftChars.value >= 50 && !generating.value)

function loadSampleDraft(type) {
  priorConflictAnalysis.value = null
  dssStore.setConflictAnalysisContext(null)
  generationForm.draftText = sampleDrafts[type] || ''
}

function clearDraft() {
  priorConflictAnalysis.value = null
  dssStore.setConflictAnalysisContext(null)
  generationForm.draftText = ''
}

function handleExportOpinion() {
  if (!currentOpinion.value) return
  const content = generateExportContent()
  const blob = new Blob([content], { type: 'text/markdown' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `DSS_Opinion_${Date.now()}.md`
  a.click()
  URL.revokeObjectURL(url)
}

function generateExportContent() {
  return `# DSS Legal Opinion

**Generated:** ${new Date().toLocaleString('id-ID')}
**Analysis Type:** ${analysisTypes.find(t => t.value === generationForm.analysisType)?.label}
**Domain:** ${domains.find(d => d.value === generationForm.domain)?.label}

---

## Executive Summary
${currentOpinion.value?.summary || 'N/A'}

## Risk Assessment
**Score:** ${currentRisk.value?.score || 0}/100
**Level:** ${currentRisk.value?.level || 'N/A'}

### Risk Factors
${currentRisk.value?.factors?.map(f => `- **${f.title}** (${f.severity}): ${f.description}`).join('\n') || 'N/A'}

### Mitigation Steps
${currentRisk.value?.mitigation?.map((m, i) => `${i+1}. ${m}`).join('\n') || 'N/A'}

## Legal Basis
${currentOpinion.value?.legal_basis?.map(b => `- **${b.article_reference}**: ${b.explanation}`).join('\n') || 'N/A'}

## Ratio Decidendi
${currentOpinion.value?.ratio_decidendi || 'N/A'}

## Recommendations
${currentOpinion.value?.recommendations?.map((r, i) => `${i+1}. ${r}`).join('\n') || 'N/A'}

---

*Generated by Lex-DSS AI Decision Support System*
`
}

function formatDate(dateString) {
  if (!dateString) return '-'
  return new Date(dateString).toLocaleDateString('id-ID', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function getRiskLevelClass(level) {
  const classes = { 'SANGAT TINGGI': 'very-high', 'TINGGI': 'high', 'SEDANG': 'medium', 'RENDAH': 'low' }
  return classes[level] || 'low'
}

function getRiskLevelType(level) {
  const types = { 'SANGAT TINGGI': 'danger', 'TINGGI': 'danger', 'SEDANG': 'warning', 'RENDAH': 'success' }
  return types[level] || 'info'
}

function getHistorySourceLabel(source) {
  return source === 'conflict_checker' ? 'Conflict Checker' : 'DSS Panel'
}

function getHistoryTypeLabel(item) {
  if (item.source === 'conflict_checker') return 'Analisis Konflik'
  return analysisTypes.find((type) => type.value === item.type)?.label || item.type
}

function viewHistoryItem(item) {
  historyDetailLoading.value = true
  dssApi.getHistoryItem(item.id)
    .then(({ data }) => {
      historyDetail.value = data
      historyDetailVisible.value = true
    })
    .catch((error) => {
      ElMessage.error(error.response?.data?.detail || 'Detail riwayat gagal dimuat.')
    })
    .finally(() => {
      historyDetailLoading.value = false
    })
}

async function deleteHistoryItem(item) {
  try {
    await ElMessageBox.confirm(
      `Riwayat “${item.title}” akan dihapus permanen. Tindakan ini tidak bisa dibatalkan.`,
      'Hapus riwayat analisis?',
      { confirmButtonText: 'Hapus', cancelButtonText: 'Batal', type: 'warning' },
    )
    await dssApi.deleteHistoryItem(item.id)
    history.value = history.value.filter((entry) => entry.id !== item.id)
    ElMessage.success('Riwayat analisis dihapus.')
  } catch (error) {
    if (error === 'cancel' || error === 'close') return
    ElMessage.error(error.response?.data?.detail || 'Riwayat gagal dihapus.')
  }
}

onMounted(() => {
  const context = dssStore.conflictAnalysisContext
  if (context) {
    priorConflictAnalysis.value = context
    generationForm.draftText = context.draftText || ''
    generationForm.analysisType = 'comprehensive'
    generationForm.domain = context.domain || 'all'
    generationForm.jurisdiction = context.jurisdiction || 'indonesia'
    currentOpinion.value = context.aiRecommendation || null
    currentRisk.value = context.riskAssessment || null
  }
  loadHistory()
})
</script>

<template>
  <div class="dss-panel-view mx-auto w-full max-w-[1600px] space-y-6">
    <div class="page-header rounded-2xl border border-slate-200/80 bg-white px-6 py-5 shadow-sm">
      <div>
        <h1 class="page-title">DSS Panel</h1>
        <p class="page-subtitle">AI Legal Decision Support System - Generate Legal Opinion & Risk Assessment</p>
      </div>
    </div>

    <el-alert
      v-if="priorConflictAnalysis"
      :title="`${priorConflictAnalysis.civicSource ? 'Isu dari Civic Moderation' : 'Draf dari Conflict Checker'}${priorConflictAnalysis.analysisId ? ` · ${priorConflictAnalysis.analysisId}` : ''}`"
      :description="priorConflictAnalysis.civicSource ? `Sumber: ${priorConflictAnalysis.civicSource.filename}. ${priorConflictAnalysis.references?.length || 0} referensi Legal Library dibawa sebagai konteks; tinjau teks lalu klik Generate Legal Opinion untuk analisis DSS.` : `${priorConflictAnalysis.conflicts?.length || 0} temuan awal dan ${priorConflictAnalysis.references?.length || 0} referensi dibawa sebagai konteks. Klik Generate Legal Opinion untuk analisis DSS yang lebih terperinci.`"
      type="info"
      show-icon
      :closable="false"
    />

    <el-card class="card mb-6">
      <el-tabs v-model="activeTab" type="card" @tab-click="handleTabClick">
        <el-tab-pane name="generate">
          <template #label>
            <span class="tab-label"><el-icon><Cpu /></el-icon> Generate Opinion</span>
          </template>
        </el-tab-pane>
        <el-tab-pane name="result" :disabled="!currentOpinion">
          <template #label>
            <span class="tab-label"><el-icon><Rank /></el-icon> Legal Opinion</span>
          </template>
        </el-tab-pane>
        <el-tab-pane name="risk" :disabled="!currentRisk">
          <template #label>
            <span class="tab-label"><el-icon><TrendCharts /></el-icon> Risk Assessment</span>
          </template>
        </el-tab-pane>
        <el-tab-pane name="history">
          <template #label>
            <span class="tab-label"><el-icon><Clock /></el-icon> History</span>
          </template>
        </el-tab-pane>
      </el-tabs>
    </el-card>

    <div v-if="activeTab === 'generate'">
      <el-row :gutter="20">
        <el-col :xs="24" :lg="12">
          <el-card class="card">
            <template #header>
              <div class="card-header">
                <span class="card-title">Konfigurasi Generasi</span>
              </div>
            </template>

            <el-form ref="generationFormComponent" :model="generationForm" label-width="140px" class="gen-form">
              <el-form-item label="Tipe Analisis">
                <el-radio-group v-model="generationForm.analysisType" class="type-group">
                  <el-radio v-for="type in analysisTypes" :key="type.value" :value="type.value" class="type-option">
                    <div class="type-title">{{ type.label }}</div>
                    <div class="type-desc">{{ type.desc }}</div>
                  </el-radio>
                </el-radio-group>
              </el-form-item>

              <el-form-item label="Domain Hukum">
                <el-select v-model="generationForm.domain" placeholder="Pilih domain" style="width: 100%;" clearable>
                  <el-option v-for="d in domains" :key="d.value" :label="d.label" :value="d.value" />
                </el-select>
              </el-form-item>

              <el-form-item label="Yurisdiksi">
                <el-select v-model="generationForm.jurisdiction" placeholder="Pilih yurisdiksi" style="width: 100%;" clearable>
                  <el-option label="Indonesia" value="indonesia" />
                  <el-option label="DKI Jakarta" value="dki-jakarta" />
                  <el-option label="Provinsi Lain" value="other-province" />
                </el-select>
              </el-form-item>

              <el-divider>Opsi Output</el-divider>

              <el-form-item label="Risk Assessment">
                <el-switch v-model="generationForm.includeRiskAssessment" active-text="Ya" inactive-text="Tidak" />
              </el-form-item>

              <el-form-item label="Rekomendasi AI">
                <el-switch v-model="generationForm.includeRecommendations" active-text="Ya" inactive-text="Tidak" />
              </el-form-item>

              <el-form-item label="Sitasi Hukum">
                <el-switch v-model="generationForm.includeCitations" active-text="Ya" inactive-text="Tidak" />
              </el-form-item>

              <el-form-item label="Confidence Threshold">
                <el-slider
                  v-model="generationForm.confidenceThreshold"
                  :min="0.5"
                  :max="0.95"
                  :step="0.05"
                  show-tooltip
                  format-tooltip="v => (v * 100).toFixed(0) + '%'"
                />
                <div style="font-size: 12px; color: #9ca3af; margin-top: 4px;">{{ (generationForm.confidenceThreshold * 100).toFixed(0) }}%</div>
              </el-form-item>

              <el-form-item label="Max Referensi">
                <el-input-number v-model="generationForm.maxReferences" :min="5" :max="50" :step="5" style="width: 100%;" />
              </el-form-item>
            </el-form>
          </el-card>

          <el-card class="card">
            <template #header>
              <div class="card-header">
                <span class="card-title">Input Draf</span>
                <div class="draft-head-actions">
                  <el-tag v-if="draftChars" type="info" effect="plain" size="small">
                    {{ draftWords }} kata
                  </el-tag>
                  <el-button
                    class="draft-clear"
                    size="small"
                    link
                    :disabled="!generationForm.draftText"
                    @click="clearDraft"
                  >
                    <el-icon><Delete /></el-icon>
                    Bersihkan
                  </el-button>
                </div>
              </div>
            </template>

            <div class="draft-field">
              <div class="draft-toolbar">
                <span class="draft-toolbar-label">Contoh draf</span>
                <div class="draft-chips">
                  <button
                    v-for="s in sampleOptions"
                    :key="s.key"
                    type="button"
                    class="draft-chip"
                    @click="loadSampleDraft(s.key)"
                  >
                    <el-icon><component :is="s.icon" /></el-icon>
                    {{ s.label }}
                  </button>
                </div>
              </div>

              <el-input
                v-model="generationForm.draftText"
                type="textarea"
                :rows="14"
                resize="vertical"
                placeholder="Tempelkan teks draf peraturan daerah, perjanjian, atau dokumen hukum di sini&#10;&#10;Format ideal:&#10;PERATURAN DAERAH ...&#10;Pasal 1&#10;(1) ...&#10;Pasal 2&#10;(1) ..."
                class="draft-textarea"
              />

              <div class="draft-meta">
                <span class="draft-meta-text">
                  {{ draftChars ? `${draftChars.toLocaleString('id-ID')} karakter` : 'Draf masih kosong' }}
                </span>
                <span v-if="draftTooShort && generationForm.draftText" class="draft-warn">
                  <el-icon><Warning /></el-icon>
                  Minimal 50 karakter
                </span>
              </div>

              <el-button
                type="primary"
                size="large"
                class="draft-submit"
                :loading="generating"
                :disabled="!canGenerate"
                @click="handleGenerate"
              >
                <el-icon v-if="!generating"><Cpu /></el-icon>
                <el-icon v-else class="is-loading"><Refresh /></el-icon>
                {{ generating ? 'Menghasilkan Legal Opinion...' : 'Generate Legal Opinion' }}
              </el-button>
            </div>
          </el-card>
        </el-col>

        <el-col :xs="24" :lg="12">
          <el-card class="card" style="height: 100%; min-height: 600px;">
            <template #header>
              <div class="card-header">
                <span class="card-title">Preview & Quick Stats</span>
              </div>
            </template>

            <div v-if="!currentOpinion" class="empty-preview">
              <el-icon style="font-size: 64px; color: #d1d5db; margin-bottom: 16px;"><DataAnalysis /></el-icon>
              <h3 style="color: #1f2937; margin-bottom: 8px;">Belum Ada Legal Opinion</h3>
              <p style="color: #6b7280; margin-bottom: 24px;">Isi form di sebelah kiri dan klik "Generate Legal Opinion" untuk memulai analisis AI</p>

              <el-card style="width: 100%;">
                <template #header>
                  <span style="font-weight: 600;">Fitur DSS Panel</span>
                </template>
                <ul style="line-height: 2; color: #374151;">
<li><el-icon style="color: #16a34a; margin-right: 8px;"><CircleCheck /></el-icon> Legal Opinion dengan Ratio Decidendi</li>
                    <li><el-icon style="color: #16a34a; margin-right: 8px;"><CircleCheck /></el-icon> Risk Score (0-100) dengan faktor detail</li>
                    <li><el-icon style="color: #16a34a; margin-right: 8px;"><CircleCheck /></el-icon> Sitasi pasal hukum otomatis (RAG)</li>
                    <li><el-icon style="color: #16a34a; margin-right: 8px;"><CircleCheck /></el-icon> Rekomendasi mitigasi actionable</li>
                    <li><el-icon style="color: #16a34a; margin-right: 8px;"><CircleCheck /></el-icon> Export ke Markdown/PDF</li>
                    <li><el-icon style="color: #16a34a; margin-right: 8px;"><CircleCheck /></el-icon> History & versioning</li>
                </ul>
              </el-card>
            </div>

            <div v-else class="preview-content">
              <RiskScoreCard
                :risk-score="currentRisk?.score || 0"
                :risk-level="currentRisk?.level || 'LOW'"
                :risk-factors="currentRisk?.factors || []"
                :mitigation-steps="currentRisk?.mitigation || []"
                :size="160"
              />

              <el-divider style="margin: 20px 0;" />

              <div class="preview-stats">
                <el-row :gutter="12">
                  <el-col :span="12">
                    <el-statistic :value="currentOpinion?.legal_basis?.length || 0" label="Dasar Hukum" value-style="color: #0ea5e9;" />
                  </el-col>
                  <el-col :span="12">
                    <el-statistic :value="currentOpinion?.recommendations?.length || 0" label="Rekomendasi" value-style="color: #16a34a;" />
                  </el-col>
                  <el-col :span="12">
                    <el-statistic :value="currentRisk?.factors?.filter(f => f.severity === 'HIGH').length || 0" label="Faktor High Risk" value-style="color: #dc2626;" />
                  </el-col>
                  <el-col :span="12">
                    <el-statistic :value="Math.round((currentOpinion?.confidence_score || 0) * 100)" label="Confidence" value-style="color: #c9a84c;" suffix="%" />
                  </el-col>
                </el-row>
              </div>

              <el-divider style="margin: 20px 0;" />

              <el-alert
                title="Siap untuk Review"
                :description="`Legal Opinion dengan ${currentOpinion?.legal_basis?.length || 0} dasar hukum dan ${currentOpinion?.recommendations?.length || 0} rekomendasi telah digenerate. Klik tab 'Legal Opinion' untuk review lengkap.`"
                type="success"
                show-icon
                closable
              />
            </div>
          </el-card>
        </el-col>
      </el-row>
    </div>

    <div v-if="activeTab === 'result' && currentOpinion">
      <LegalOpinionPanel
        :draft-text="generationForm.draftText"
        :references="[]"
        :ai-recommendation="currentOpinion"
        :conflicts="[]"
        :loading="false"
        @export-opinion="handleExportOpinion"
      />
    </div>

    <div v-if="activeTab === 'risk' && currentRisk">
      <el-row :gutter="20">
        <el-col :xs="24" :lg="8">
          <el-card class="card">
            <template #header>
              <span class="card-title">Risk Score</span>
            </template>
            <RiskScoreCard
              :risk-score="currentRisk.score"
              :risk-level="currentRisk.level"
              :risk-factors="currentRisk.factors"
              :mitigation-steps="currentRisk.mitigation"
              :size="220"
            />
          </el-card>
        </el-col>

        <el-col :xs="24" :lg="16">
          <el-card class="card">
            <template #header>
              <span class="card-title">Detail Faktor Risiko</span>
            </template>
            <el-table :data="currentRisk.factors" border stripe style="width: 100%">
              <el-table-column prop="title" label="Faktor Risiko" min-width="200" />
              <el-table-column prop="description" label="Deskripsi" min-width="300" show-overflow-tooltip />
              <el-table-column prop="severity" label="Severity" width="120">
                <template #default="scope">
                  <el-tag :type="getSeverityTagType(scope.row.severity)" effect="plain">{{ scope.row.severity }}</el-tag>
                </template>
              </el-table-column>
            </el-table>

            <el-divider style="margin: 20px 0;" />

            <div class="card-title" style="margin-bottom: 16px;">Langkah Mitigasi</div>
            <ol style="line-height: 2.2; color: #374151; padding-left: 20px;">
              <li v-for="(step, index) in currentRisk.mitigation" :key="index">{{ step }}</li>
            </ol>
          </el-card>
        </el-col>
      </el-row>
    </div>

    <div v-if="activeTab === 'history'">
      <el-card class="card">
        <template #header>
          <div class="card-header">
            <span class="card-title">Riwayat Analisis DSS</span>
            <el-button size="small" @click="loadHistory" :loading="historyLoading"><el-icon><Refresh /></el-icon></el-button>
          </div>
        </template>

        <el-table
          v-loading="historyLoading"
          :data="history"
          border
          stripe
          style="width: 100%"
          @row-click="viewHistoryItem"
        >
          <el-table-column prop="id" label="ID" width="150" />
          <el-table-column prop="title" label="Judul Analisis" min-width="200" />
          <el-table-column prop="source" label="Sumber" width="150">
            <template #default="scope">
              <el-tag size="small" effect="plain">{{ getHistorySourceLabel(scope.row.source) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="type" label="Tipe" width="160">
            <template #default="scope">
              <el-tag size="small" effect="plain">{{ getHistoryTypeLabel(scope.row) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="riskScore" label="Risk Score" width="120">
            <template #default="scope">
              <el-tag :type="getRiskLevelType(scope.row.riskLevel)" effect="plain">{{ scope.row.riskScore }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="riskLevel" label="Level" width="120">
            <template #default="scope">
              <el-tag :type="getRiskLevelType(scope.row.riskLevel)" effect="plain">{{ scope.row.riskLevel }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="date" label="Tanggal" width="180">
            <template #default="scope">{{ formatDate(scope.row.date) }}</template>
          </el-table-column>
          <el-table-column prop="status" label="Status" width="120">
            <template #default="scope">
              <el-tag :type="scope.row.status === 'completed' ? 'success' : 'info'" effect="plain">{{ scope.row.status }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="Aksi" width="120" fixed="right">
            <template #default="scope">
              <el-button size="small" link :loading="historyDetailLoading" @click.stop="viewHistoryItem(scope.row)" aria-label="Lihat detail riwayat"><el-icon><View /></el-icon></el-button>
              <el-button size="small" link danger @click.stop="deleteHistoryItem(scope.row)"><el-icon><Delete /></el-icon></el-button>
            </template>
          </el-table-column>
        </el-table>
        <el-empty v-if="!historyLoading && history.length === 0" description="Belum ada analisis dari DSS Panel atau Conflict Checker" />
      </el-card>
    </div>

    <el-dialog v-model="historyDetailVisible" :title="historyDetail?.title || 'Detail riwayat analisis'" width="min(820px, 94vw)">
      <template v-if="historyDetail">
        <el-descriptions border :column="2" class="history-detail-descriptions">
          <el-descriptions-item label="Sumber">{{ getHistorySourceLabel(historyDetail.source) }}</el-descriptions-item>
          <el-descriptions-item label="Jenis">{{ getHistoryTypeLabel(historyDetail) }}</el-descriptions-item>
          <el-descriptions-item label="Risk Score">{{ historyDetail.risk_score }} / 100</el-descriptions-item>
          <el-descriptions-item label="Tingkat Risiko">{{ historyDetail.risk_level }}</el-descriptions-item>
          <el-descriptions-item label="Tanggal">{{ formatDate(historyDetail.date) }}</el-descriptions-item>
          <el-descriptions-item label="Temuan Konflik">{{ historyDetailConflicts.length }}</el-descriptions-item>
        </el-descriptions>

        <section v-if="historyDetailOpinion?.summary" class="history-detail-section">
          <h3>Ringkasan</h3>
          <p>{{ historyDetailOpinion.summary }}</p>
        </section>
        <section v-if="historyDetail.draft_text" class="history-detail-section">
          <h3>Draf yang Dianalisis</h3>
          <pre class="history-detail-draft">{{ historyDetail.draft_text }}</pre>
        </section>
        <section v-if="historyDetail.ai_recommendation || historyDetailOpinion?.ratio_decidendi" class="history-detail-section">
          <h3>Penalaran Hukum</h3>
          <p class="history-detail-ratio">{{ historyDetailOpinion?.ratio_decidendi || historyDetail.ai_recommendation }}</p>
        </section>
        <section v-if="historyDetailReferences.length" class="history-detail-section">
          <h3>Referensi Hukum ({{ historyDetailReferences.length }})</h3>
          <ul>
            <li v-for="(reference, index) in historyDetailReferences" :key="reference.id || index">
              <strong>{{ reference.document_title }} {{ reference.article_number }}</strong>
              <span v-if="reference.content"> — {{ reference.content }}</span>
            </li>
          </ul>
        </section>
        <section v-if="historyDetailConflicts.length" class="history-detail-section">
          <h3>Temuan Conflict Checker</h3>
          <ul>
            <li v-for="(conflict, index) in historyDetailConflicts" :key="conflict.id || index">
              <strong>{{ conflict.conflict_type }} ({{ conflict.severity }})</strong>: {{ conflict.description }}
            </li>
          </ul>
        </section>
      </template>
    </el-dialog>
  </div>
</template>

<script>
export default {
  methods: {
    handleTabClick(tab) {
      if (tab.name === 'result' && !this.currentOpinion) {
        this.activeTab = 'generate'
      }
      if (tab.name === 'risk' && !this.currentRisk) {
        this.activeTab = 'generate'
      }
    },
    getSeverityTagType(severity) {
      const types = { HIGH: 'danger', MEDIUM: 'warning', LOW: 'success' }
      return types[severity] || 'info'
    },
  },
}
</script>

<style scoped>
.history-detail-section {
  margin-top: 20px;
  color: var(--text-primary);
  text-align: justify;
}

.history-detail-section h3 {
  margin-bottom: 8px;
  color: var(--legal-dark);
  font-size: 14px;
  text-align: left;
}

.history-detail-section p,
.history-detail-section li {
  color: var(--text-secondary);
  font-size: 13px;
  line-height: 1.7;
}

.history-detail-section ul {
  display: grid;
  gap: 8px;
  padding-left: 20px;
}

.history-detail-draft {
  max-height: 260px;
  overflow: auto;
  padding: 12px;
  border: 1px solid var(--border-light);
  border-radius: 8px;
  color: var(--text-primary);
  background: var(--bg-secondary);
  font: inherit;
  text-align: justify;
  white-space: pre-wrap;
}

.history-detail-ratio {
  text-align: justify;
  white-space: pre-wrap;
}

.history-detail-descriptions :deep(.el-descriptions__content) {
  text-align: justify;
}

.gen-form .el-form-item {
  margin-bottom: 20px;
}

.empty-preview {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 40px 20px;
  text-align: center;
  height: 100%;
}

.preview-content {
  padding: 10px 0;
}

.preview-stats {
  padding: 10px 0;
}

.draft-field {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.draft-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.draft-toolbar-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.draft-chips {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.draft-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  font-size: 12px;
  font-weight: 500;
  color: var(--legal-dark);
  background: var(--bg-secondary);
  border: 1px solid var(--border-light);
  border-radius: 999px;
  cursor: pointer;
  transition: all var(--transition-normal);
}

.draft-chip:hover {
  border-color: var(--primary-color);
  background: var(--stat-primary-soft);
  color: var(--stat-info);
}

.draft-chip:active {
  transform: translateY(1px);
}

.draft-head-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.draft-clear {
  color: var(--text-tertiary);
  padding: 4px 8px;
}

.draft-clear:not(.is-disabled):hover {
  color: var(--danger-color);
  background: var(--stat-danger-soft);
}

.draft-textarea :deep(.el-textarea__inner) {
  font-family: 'Merriweather', Georgia, serif;
  font-size: 13.5px;
  line-height: 1.85;
  padding: 14px 16px;
  color: var(--text-primary);
  background: #fdfdfc;
  border-radius: var(--radius-md);
}

.draft-textarea :deep(.el-textarea__inner:focus) {
  background: var(--bg-tertiary);
}

.draft-textarea :deep(.el-textarea__inner::placeholder) {
  color: var(--text-tertiary);
  font-size: 12.5px;
  line-height: 1.7;
}

.draft-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px 12px;
  flex-wrap: wrap;
  font-size: 12px;
  color: var(--text-tertiary);
}

.draft-warn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
  flex: 1 1 auto;
  justify-content: flex-end;
  color: var(--warning-color);
  text-align: right;
}

.draft-warn :deep(.el-icon) {
  flex-shrink: 0;
}

.draft-submit {
  width: 100%;
  margin-top: 2px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}
</style>
