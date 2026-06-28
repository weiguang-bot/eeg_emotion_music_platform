<template>
  <div class="project-manage-page">
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>科研管理</el-breadcrumb-item>
      <el-breadcrumb-item>实验项目</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card">
      <div slot="header">项目筛选</div>
      <el-form :inline="true" label-width="80px">
        <el-form-item label="关键词">
          <el-input
            v-model="keyword"
            clearable
            prefix-icon="el-icon-search"
            placeholder="搜索项目名称、编号或说明"
            style="width: 300px"
            @keyup.enter.native="loadProjects"
          ></el-input>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" icon="el-icon-search" :loading="loading" @click="loadProjects">查询</el-button>
          <el-button @click="resetFilter">重置</el-button>
          <el-button type="success" icon="el-icon-plus" @click="openCreate">新增项目</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card class="page-card">
      <div slot="header" class="card-header-row">
        <span>实验项目列表</span>
        <el-tag type="info">项目详情已串联：被试、数据、质控、情绪识别、干预记录和报告</el-tag>
      </div>

      <el-table :data="projects" border stripe v-loading="loading">
        <el-table-column type="index" label="序号" width="70"></el-table-column>
        <el-table-column prop="name" label="项目名称" min-width="180" show-overflow-tooltip></el-table-column>
        <el-table-column prop="code" label="项目编号" width="150" show-overflow-tooltip></el-table-column>
        <el-table-column prop="owner_name" label="负责人" width="120" show-overflow-tooltip></el-table-column>
        <el-table-column prop="member_count" label="成员数" width="90"></el-table-column>
        <el-table-column prop="subject_count" label="被试数" width="90"></el-table-column>
        <el-table-column prop="dataset_count" label="数据数" width="90"></el-table-column>
        <el-table-column prop="status" label="状态" width="110"></el-table-column>
        <el-table-column prop="start_date" label="开始日期" width="120"></el-table-column>
        <el-table-column prop="end_date" label="结束日期" width="120"></el-table-column>
        <el-table-column label="操作" width="360" fixed="right">
          <template slot-scope="scope">
            <el-button size="mini" type="primary" icon="el-icon-s-data" @click="openProjectCenter(scope.row)">详情</el-button>
            <el-button size="mini" type="success" icon="el-icon-user" @click="openProjectSubjects(scope.row)">被试</el-button>
            <el-button size="mini" icon="el-icon-edit" @click="openEdit(scope.row)">编辑</el-button>
            <el-button size="mini" type="danger" icon="el-icon-delete" @click="deleteProject(scope.row)">归档</el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-empty v-if="!loading && projects.length === 0" description="暂无实验项目"></el-empty>
    </el-card>

    <el-dialog :title="form.id ? '编辑实验项目' : '新增实验项目'" :visible.sync="dialogVisible" width="620px" :close-on-click-modal="false">
      <el-form :model="form" label-width="100px">
        <el-form-item label="项目名称">
          <el-input v-model="form.name" placeholder="请输入项目名称"></el-input>
        </el-form-item>
        <el-form-item label="项目编号">
          <el-input v-model="form.code" placeholder="例如 EEG-MUSIC-001，不填则后端自动生成"></el-input>
        </el-form-item>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="开始日期">
              <el-input v-model="form.start_date" placeholder="YYYY-MM-DD"></el-input>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="结束日期">
              <el-input v-model="form.end_date" placeholder="YYYY-MM-DD"></el-input>
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="状态">
          <el-select v-model="form.status" style="width: 100%">
            <el-option label="active" value="active"></el-option>
            <el-option label="closed" value="closed"></el-option>
          </el-select>
        </el-form-item>
        <el-form-item label="项目说明">
          <el-input v-model="form.description" type="textarea" :rows="4" placeholder="说明实验目的、数据来源或使用场景"></el-input>
        </el-form-item>
      </el-form>
      <div slot="footer">
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveProject">保存</el-button>
      </div>
    </el-dialog>

    <el-dialog
      :title="currentProject ? `项目被试：${currentProject.name}` : '项目被试'"
      :visible.sync="subjectDialogVisible"
      width="900px"
      :close-on-click-modal="false"
    >
      <el-card shadow="never" class="inner-card">
        <div slot="header">添加已有被试到当前项目</div>
        <el-form :inline="true" label-width="90px">
          <el-form-item label="选择被试">
            <el-select v-model="projectSubjectForm.subject_id" filterable clearable placeholder="选择已有被试档案" style="width: 260px">
              <el-option v-for="item in availableSubjects" :key="item.id" :label="subjectLabel(item)" :value="item.id"></el-option>
            </el-select>
          </el-form-item>
          <el-form-item label="项目内编号">
            <el-input v-model="projectSubjectForm.project_subject_code" placeholder="例如 P001-S001" style="width: 160px"></el-input>
          </el-form-item>
          <el-form-item label="实验分组">
            <el-input v-model="projectSubjectForm.group_name" placeholder="实验组/对照组" style="width: 160px"></el-input>
          </el-form-item>
          <el-form-item>
            <el-button type="primary" :loading="subjectSaving" @click="addSubjectToProject">加入项目</el-button>
          </el-form-item>
        </el-form>
      </el-card>

      <el-table :data="projectSubjects" border stripe v-loading="subjectLoading" class="subject-table">
        <el-table-column type="index" label="序号" width="70"></el-table-column>
        <el-table-column prop="subject_code" label="全局被试编号" width="140" show-overflow-tooltip></el-table-column>
        <el-table-column prop="name" label="姓名/代号" width="120" show-overflow-tooltip></el-table-column>
        <el-table-column prop="bind_username" label="绑定用户" width="120" show-overflow-tooltip>
          <template slot-scope="scope">
            <el-tag v-if="scope.row.bind_username" size="mini" type="success">{{ scope.row.bind_username }}</el-tag>
            <el-tag v-else size="mini" type="info">匿名被试</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="项目内信息" min-width="220" show-overflow-tooltip>
          <template slot-scope="scope">
            {{ projectSubjectText(scope.row) }}
          </template>
        </el-table-column>
        <el-table-column prop="notes" label="备注" min-width="180" show-overflow-tooltip></el-table-column>
        <el-table-column label="操作" width="180" fixed="right">
          <template slot-scope="scope">
            <el-button size="mini" type="primary" icon="el-icon-document" @click="openSubjectDatasets(scope.row)">数据</el-button>
            <el-button size="mini" type="danger" icon="el-icon-remove" @click="removeSubjectFromProject(scope.row)">移除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div slot="footer">
        <el-button @click="subjectDialogVisible = false">关闭</el-button>
      </div>
    </el-dialog>

    <el-dialog
      :title="centerProject ? `项目详情中心：${centerProject.name}` : '项目详情中心'"
      :visible.sync="centerVisible"
      width="1180px"
      top="5vh"
      :close-on-click-modal="false"
    >
      <div v-if="centerProject" class="project-center">
        <el-alert
          title="项目详情中心展示当前项目绑定数据，以及项目被试名下未绑定其他项目的 EEG 数据；已绑定其他项目的数据不会被混入。"
          type="info"
          :closable="false"
          class="center-alert"
        ></el-alert>

        <el-tabs v-model="activeTab" @tab-click="handleTabClick">
          <el-tab-pane label="项目概览" name="overview">
            <el-row :gutter="14" class="stat-row">
              <el-col :span="4" v-for="item in statCards" :key="item.label">
                <div class="stat-card">
                  <div class="stat-value">{{ item.value }}</div>
                  <div class="stat-label">{{ item.label }}</div>
                </div>
              </el-col>
            </el-row>

            <el-card shadow="never" class="inner-card">
              <div slot="header">项目基本信息</div>
              <el-descriptions :column="2" border>
                <el-descriptions-item label="项目名称">{{ centerProject.name }}</el-descriptions-item>
                <el-descriptions-item label="项目编号">{{ centerProject.code }}</el-descriptions-item>
                <el-descriptions-item label="负责人">{{ centerProject.owner_name || '-' }}</el-descriptions-item>
                <el-descriptions-item label="状态">{{ centerProject.status || '-' }}</el-descriptions-item>
                <el-descriptions-item label="开始日期">{{ centerProject.start_date || '-' }}</el-descriptions-item>
                <el-descriptions-item label="结束日期">{{ centerProject.end_date || '-' }}</el-descriptions-item>
                <el-descriptions-item label="最近数据上传">{{ overview.latest_dataset_time || '-' }}</el-descriptions-item>
                <el-descriptions-item label="最近情绪识别">{{ overview.latest_emotion_time || '-' }}</el-descriptions-item>
              </el-descriptions>
            </el-card>

            <el-card shadow="never" class="inner-card">
              <div slot="header">项目情绪分布</div>
              <el-tag
                v-for="item in emotionDistributionList"
                :key="item.label"
                type="success"
                class="distribution-tag"
              >
                {{ item.label }}：{{ item.count }} 次
              </el-tag>
              <el-empty v-if="emotionDistributionList.length === 0" description="暂无情绪识别结果"></el-empty>
            </el-card>
          </el-tab-pane>

          <el-tab-pane label="项目被试" name="subjects">
            <el-table :data="projectSubjects" border stripe v-loading="subjectLoading">
              <el-table-column type="index" label="序号" width="70"></el-table-column>
              <el-table-column prop="subject_code" label="被试编号" width="140" show-overflow-tooltip></el-table-column>
              <el-table-column prop="name" label="姓名/代号" width="120" show-overflow-tooltip></el-table-column>
              <el-table-column prop="bind_username" label="绑定用户" width="120" show-overflow-tooltip></el-table-column>
              <el-table-column label="项目内信息" min-width="220" show-overflow-tooltip>
                <template slot-scope="scope">{{ projectSubjectText(scope.row) }}</template>
              </el-table-column>
              <el-table-column prop="notes" label="备注" min-width="180" show-overflow-tooltip></el-table-column>
              <el-table-column label="操作" width="110">
                <template slot-scope="scope">
                  <el-button size="mini" type="primary" @click="openSubjectDatasets(scope.row)">查看数据</el-button>
                </template>
              </el-table-column>
            </el-table>
          </el-tab-pane>

          <el-tab-pane label="项目数据" name="datasets">
            <el-table :data="projectDatasets" border stripe v-loading="centerLoading.datasets">
              <el-table-column type="index" label="序号" width="70"></el-table-column>
              <el-table-column prop="filename" label="文件名" min-width="220" show-overflow-tooltip></el-table-column>
              <el-table-column prop="subject_code" label="被试编号" width="130" show-overflow-tooltip></el-table-column>
              <el-table-column prop="subject_name" label="被试名称" width="120" show-overflow-tooltip></el-table-column>
              <el-table-column prop="owner_name" label="上传用户" width="110" show-overflow-tooltip></el-table-column>
              <el-table-column prop="display_type" label="数据类型" width="130" show-overflow-tooltip></el-table-column>
              <el-table-column prop="status" label="状态" width="110"></el-table-column>
              <el-table-column label="质量" width="120">
                <template slot-scope="scope">
                  <el-tag v-if="scope.row.quality_score !== null && scope.row.quality_score !== undefined" size="mini" type="success">
                    {{ scope.row.quality_score }} / {{ scope.row.quality_level || '-' }}
                  </el-tag>
                  <span v-else>-</span>
                </template>
              </el-table-column>
              <el-table-column label="情绪" width="130">
                <template slot-scope="scope">
                  <el-tag v-if="scope.row.emotion_label" size="mini" type="primary">{{ scope.row.emotion_label }}</el-tag>
                  <span v-else>-</span>
                </template>
              </el-table-column>
              <el-table-column prop="created_at" label="上传时间" width="170" show-overflow-tooltip></el-table-column>
            </el-table>
          </el-tab-pane>

          <el-tab-pane label="质量评价" name="quality">
            <el-table :data="projectQuality" border stripe v-loading="centerLoading.quality">
              <el-table-column type="index" label="序号" width="70"></el-table-column>
              <el-table-column prop="dataset_filename" label="数据文件" min-width="220" show-overflow-tooltip></el-table-column>
              <el-table-column prop="subject_code" label="被试编号" width="130" show-overflow-tooltip></el-table-column>
              <el-table-column prop="score" label="质量分" width="100"></el-table-column>
              <el-table-column prop="level" label="质量等级" width="120"></el-table-column>
              <el-table-column prop="artifact_summary" label="异常概述" min-width="220" show-overflow-tooltip></el-table-column>
              <el-table-column prop="suggestion" label="处理建议" min-width="220" show-overflow-tooltip></el-table-column>
              <el-table-column prop="created_at" label="评价时间" width="170" show-overflow-tooltip></el-table-column>
            </el-table>
          </el-tab-pane>

          <el-tab-pane label="情绪识别" name="emotions">
            <el-table :data="projectEmotions" border stripe v-loading="centerLoading.emotions">
              <el-table-column type="index" label="序号" width="70"></el-table-column>
              <el-table-column prop="dataset_filename" label="数据文件" min-width="220" show-overflow-tooltip></el-table-column>
              <el-table-column prop="subject_code" label="被试编号" width="130" show-overflow-tooltip></el-table-column>
              <el-table-column prop="emotion_label" label="情绪标签" width="120"></el-table-column>
              <el-table-column prop="confidence" label="置信度" width="110"></el-table-column>
              <el-table-column prop="risk_level" label="风险等级" width="110"></el-table-column>
              <el-table-column prop="model_version" label="模型版本" width="130" show-overflow-tooltip></el-table-column>
              <el-table-column prop="created_at" label="识别时间" width="170" show-overflow-tooltip></el-table-column>
            </el-table>
          </el-tab-pane>

          <el-tab-pane label="干预记录" name="interventions">
            <el-table :data="projectInterventions" border stripe v-loading="centerLoading.interventions">
              <el-table-column type="index" label="序号" width="70"></el-table-column>
              <el-table-column prop="dataset_filename" label="数据文件" min-width="180" show-overflow-tooltip></el-table-column>
              <el-table-column prop="subject_code" label="被试编号" width="130" show-overflow-tooltip></el-table-column>
              <el-table-column prop="emotion_label" label="关联情绪" width="110"></el-table-column>
              <el-table-column prop="plan_name" label="干预方案" width="150" show-overflow-tooltip></el-table-column>
              <el-table-column prop="track_names" label="推荐音乐" min-width="220" show-overflow-tooltip></el-table-column>
              <el-table-column prop="duration_minutes" label="时长/分钟" width="100"></el-table-column>
              <el-table-column prop="feedback" label="反馈" min-width="160" show-overflow-tooltip></el-table-column>
              <el-table-column prop="created_at" label="干预时间" width="170" show-overflow-tooltip></el-table-column>
            </el-table>
          </el-tab-pane>

          <el-tab-pane label="科研报告" name="reports">
            <el-table :data="projectReports" border stripe v-loading="centerLoading.reports">
              <el-table-column type="index" label="序号" width="70"></el-table-column>
              <el-table-column prop="title" label="报告标题" min-width="220" show-overflow-tooltip></el-table-column>
              <el-table-column prop="dataset_filename" label="关联数据" min-width="200" show-overflow-tooltip></el-table-column>
              <el-table-column prop="subject_code" label="被试编号" width="130" show-overflow-tooltip></el-table-column>
              <el-table-column prop="report_type" label="报告类型" width="140" show-overflow-tooltip></el-table-column>
              <el-table-column prop="username" label="生成人" width="110" show-overflow-tooltip></el-table-column>
              <el-table-column prop="created_at" label="生成时间" width="170" show-overflow-tooltip></el-table-column>
            </el-table>
          </el-tab-pane>
        </el-tabs>
      </div>

      <div slot="footer">
        <el-button @click="centerVisible = false">关闭</el-button>
        <el-button type="primary" icon="el-icon-refresh" @click="refreshActiveTab">刷新当前页</el-button>
      </div>
    </el-dialog>

    <el-dialog
      :title="subjectDatasetTitle"
      :visible.sync="subjectDatasetVisible"
      width="960px"
      :close-on-click-modal="false"
    >
      <el-table :data="subjectDatasets" border stripe v-loading="subjectDatasetLoading">
        <el-table-column type="index" label="序号" width="70"></el-table-column>
        <el-table-column prop="filename" label="文件名" min-width="220" show-overflow-tooltip></el-table-column>
        <el-table-column prop="session_name" label="Session" width="120" show-overflow-tooltip></el-table-column>
        <el-table-column prop="display_type" label="数据类型" width="140" show-overflow-tooltip></el-table-column>
        <el-table-column prop="status" label="状态" width="120"></el-table-column>
        <el-table-column prop="quality_score" label="质量分" width="100"></el-table-column>
        <el-table-column prop="emotion_label" label="情绪标签" width="120"></el-table-column>
        <el-table-column prop="created_at" label="上传时间" width="170" show-overflow-tooltip></el-table-column>
      </el-table>
      <div slot="footer">
        <el-button @click="subjectDatasetVisible = false">关闭</el-button>
      </div>
    </el-dialog>
  </div>
</template>

<script>
export default {
  name: 'ProjectManage',

  data () {
    return {
      projects: [],
      keyword: '',
      loading: false,
      saving: false,
      dialogVisible: false,
      form: this.emptyForm(),

      subjectDialogVisible: false,
      currentProject: null,
      projectSubjects: [],
      availableSubjects: [],
      subjectLoading: false,
      subjectSaving: false,
      projectSubjectForm: this.emptyProjectSubjectForm(),

      centerVisible: false,
      centerProject: null,
      activeTab: 'overview',
      overview: {},
      projectDatasets: [],
      projectQuality: [],
      projectEmotions: [],
      projectInterventions: [],
      projectReports: [],
      loadedTabs: {},
      centerLoading: {
        overview: false,
        datasets: false,
        quality: false,
        emotions: false,
        interventions: false,
        reports: false
      },

      subjectDatasetVisible: false,
      subjectDatasetLoading: false,
      currentSubject: null,
      subjectDatasets: []
    }
  },

  computed: {
    statCards () {
      return [
        { label: '被试数', value: this.overview.subject_count || 0 },
        { label: '数据数', value: this.overview.dataset_count || 0 },
        { label: '质控记录', value: this.overview.quality_count || 0 },
        { label: '识别记录', value: this.overview.emotion_count || 0 },
        { label: '干预记录', value: this.overview.intervention_count || 0 },
        { label: '报告数', value: this.overview.report_count || 0 }
      ]
    },

    emotionDistributionList () {
      const data = this.overview.emotion_distribution || {}
      return Object.keys(data).map(key => ({ label: key, count: data[key] }))
    },

    subjectDatasetTitle () {
      if (!this.currentSubject) return '项目被试数据'
      return `项目被试数据：${this.currentSubject.subject_code || this.currentSubject.id}`
    }
  },

  created () {
    this.loadProjects()
  },

  methods: {
    emptyForm () {
      return {
        id: null,
        name: '',
        code: '',
        description: '',
        status: 'active',
        start_date: '',
        end_date: ''
      }
    },

    emptyProjectSubjectForm () {
      return {
        subject_id: '',
        project_subject_code: '',
        group_name: '',
        notes: ''
      }
    },

    async loadProjects () {
      this.loading = true
      try {
        const resp = await this.$http.get('/research/projects', {
          params: { keyword: this.keyword }
        })
        const data = this.$unwrap(resp)
        this.projects = Array.isArray(data) ? data : []
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '项目列表加载失败')
      } finally {
        this.loading = false
      }
    },

    resetFilter () {
      this.keyword = ''
      this.loadProjects()
    },

    openCreate () {
      this.form = this.emptyForm()
      this.dialogVisible = true
    },

    openEdit (row) {
      this.form = Object.assign(this.emptyForm(), row)
      this.dialogVisible = true
    },

    async saveProject () {
      if (!this.form.name) {
        this.$msg.warning('请输入项目名称')
        return
      }

      this.saving = true
      try {
        if (this.form.id) {
          await this.$http.put(`/research/projects/${this.form.id}`, this.form)
        } else {
          await this.$http.post('/research/projects', this.form)
        }
        this.$msg.success('项目保存成功')
        this.dialogVisible = false
        await this.loadProjects()
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '项目保存失败')
      } finally {
        this.saving = false
      }
    },

    async deleteProject (row) {
      try {
        await this.$confirm(`确定归档项目「${row.name}」吗？`, '提示', {
          type: 'warning'
        })
        await this.$http.delete(`/research/projects/${row.id}`)
        this.$msg.success('项目已归档')
        await this.loadProjects()
      } catch (e) {
        if (e !== 'cancel' && e !== 'close') {
          this.$msg.error(this.pickErrorMessage(e) || '项目归档失败')
        }
      }
    },

    async openProjectSubjects (row) {
      this.currentProject = row
      this.projectSubjectForm = this.emptyProjectSubjectForm()
      this.subjectDialogVisible = true
      await Promise.all([
        this.loadProjectSubjects(),
        this.loadAvailableSubjects()
      ])
    },

    async loadProjectSubjects () {
      const project = this.currentProject || this.centerProject
      if (!project) return

      this.subjectLoading = true
      try {
        const resp = await this.$http.get(`/research/projects/${project.id}/subjects`)
        const data = this.$unwrap(resp)
        this.projectSubjects = Array.isArray(data) ? data : []
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '项目被试加载失败')
      } finally {
        this.subjectLoading = false
      }
    },

    async loadAvailableSubjects () {
      try {
        const resp = await this.$http.get('/research/subjects')
        const data = this.$unwrap(resp)
        this.availableSubjects = Array.isArray(data) ? data : []
      } catch (e) {
        this.availableSubjects = []
      }
    },

    async addSubjectToProject () {
      if (!this.currentProject) return
      if (!this.projectSubjectForm.subject_id) {
        this.$msg.warning('请选择被试')
        return
      }

      this.subjectSaving = true
      try {
        await this.$http.post(`/research/projects/${this.currentProject.id}/subjects`, this.projectSubjectForm)
        this.$msg.success('被试已加入项目')
        this.projectSubjectForm = this.emptyProjectSubjectForm()
        await this.loadProjectSubjects()
        await this.loadProjects()
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '加入项目失败')
      } finally {
        this.subjectSaving = false
      }
    },

    async removeSubjectFromProject (row) {
      if (!this.currentProject || !row) return
      try {
        await this.$confirm(`确定将被试「${row.subject_code}」从当前项目移除吗？不会删除被试档案和 EEG 数据。`, '提示', {
          type: 'warning'
        })
        await this.$http.delete(`/research/projects/${this.currentProject.id}/subjects/${row.id}`)
        this.$msg.success('已从项目移除被试')
        await this.loadProjectSubjects()
        await this.loadProjects()
      } catch (e) {
        if (e !== 'cancel' && e !== 'close') {
          this.$msg.error(this.pickErrorMessage(e) || '移除失败')
        }
      }
    },

    async openProjectCenter (row) {
      this.centerProject = row
      this.currentProject = row
      this.activeTab = 'overview'
      this.centerVisible = true
      this.loadedTabs = {}
      this.projectDatasets = []
      this.projectQuality = []
      this.projectEmotions = []
      this.projectInterventions = []
      this.projectReports = []
      await Promise.all([
        this.loadOverview(true),
        this.loadProjectSubjects()
      ])
    },

    handleTabClick () {
      this.loadActiveTab()
    },

    async refreshActiveTab () {
      await this.loadActiveTab(true)
    },

    async loadActiveTab (force) {
      const tab = this.activeTab
      if (tab === 'overview') return this.loadOverview(force)
      if (tab === 'subjects') return this.loadProjectSubjects()
      if (tab === 'datasets') return this.loadCenterList('datasets', `/research/projects/${this.centerProject.id}/datasets`, 'projectDatasets', force)
      if (tab === 'quality') return this.loadCenterList('quality', `/research/projects/${this.centerProject.id}/quality`, 'projectQuality', force)
      if (tab === 'emotions') return this.loadCenterList('emotions', `/research/projects/${this.centerProject.id}/emotions`, 'projectEmotions', force)
      if (tab === 'interventions') return this.loadCenterList('interventions', `/research/projects/${this.centerProject.id}/interventions`, 'projectInterventions', force)
      if (tab === 'reports') return this.loadCenterList('reports', `/research/projects/${this.centerProject.id}/reports`, 'projectReports', force)
    },

    async loadOverview (force) {
      if (!this.centerProject) return
      if (this.loadedTabs.overview && !force) return

      this.centerLoading.overview = true
      try {
        const resp = await this.$http.get(`/research/projects/${this.centerProject.id}/overview`)
        const data = this.$unwrap(resp)
        this.overview = data || {}
        if (this.overview.project) {
          this.centerProject = Object.assign({}, this.centerProject, this.overview.project)
        }
        this.loadedTabs.overview = true
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '项目概览加载失败')
      } finally {
        this.centerLoading.overview = false
      }
    },

    async loadCenterList (tab, url, target, force) {
      if (!this.centerProject) return
      if (this.loadedTabs[tab] && !force) return

      this.centerLoading[tab] = true
      try {
        const resp = await this.$http.get(url)
        const data = this.$unwrap(resp)
        this[target] = Array.isArray(data) ? data : []
        this.loadedTabs[tab] = true
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '项目详情数据加载失败')
      } finally {
        this.centerLoading[tab] = false
      }
    },

    async openSubjectDatasets (row) {
      const project = this.currentProject || this.centerProject
      if (!project || !row) return

      this.currentSubject = row
      this.subjectDatasetVisible = true
      this.subjectDatasetLoading = true
      try {
        const resp = await this.$http.get(`/research/projects/${project.id}/subjects/${row.id}/datasets`)
        const data = this.$unwrap(resp)
        this.subjectDatasets = Array.isArray(data) ? data : []
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '被试项目数据加载失败')
      } finally {
        this.subjectDatasetLoading = false
      }
    },

    subjectLabel (item) {
      if (!item) return ''
      const userText = item.bind_username ? `｜${item.bind_username}` : '｜匿名'
      return `${item.subject_code || item.id}${item.name ? '｜' + item.name : ''}${userText}`
    },

    projectSubjectText (row) {
      const project = this.currentProject || this.centerProject
      if (!row || !Array.isArray(row.projects) || !project) return '-'
      const link = row.projects.find(item => item.project_id === project.id)
      if (!link) return '-'
      const parts = [
        link.project_subject_code ? `项目编号：${link.project_subject_code}` : '',
        link.group_name ? `分组：${link.group_name}` : '',
        link.enrollment_status ? `状态：${link.enrollment_status}` : ''
      ].filter(Boolean)
      return parts.join('；') || '-'
    },

    pickErrorMessage (e) {
      if (!e || !e.response || !e.response.data) return ''
      const data = e.response.data
      return data.message || data.msg || data.error || ''
    }
  }
}
</script>

<style scoped>
.project-manage-page {
  width: 100%;
}

.page-card {
  margin-top: 18px;
  border-radius: 14px;
}

.card-header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.inner-card {
  margin-bottom: 14px;
}

.subject-table {
  width: 100%;
}

.project-center {
  min-height: 540px;
}

.center-alert {
  margin-bottom: 14px;
}

.stat-row {
  margin-bottom: 14px;
}

.stat-card {
  border: 1px solid #e5e7eb;
  border-radius: 12px;
  padding: 16px 12px;
  background: #f8fafc;
  text-align: center;
}

.stat-value {
  font-size: 26px;
  font-weight: 700;
  color: #1f2937;
}

.stat-label {
  margin-top: 6px;
  font-size: 13px;
  color: #64748b;
}

.distribution-tag {
  margin-right: 8px;
  margin-bottom: 8px;
}
</style>
