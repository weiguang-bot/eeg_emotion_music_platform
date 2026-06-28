<template>
  <div class="subject-manage-page">
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>科研管理</el-breadcrumb-item>
      <el-breadcrumb-item>被试档案</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card">
      <div slot="header">被试筛选</div>
      <el-form :inline="true" label-width="80px">
        <el-form-item label="实验项目">
          <el-select v-model="projectId" clearable filterable placeholder="全部被试档案" style="width: 280px" @change="loadSubjects">
            <el-option v-for="project in projects" :key="project.id" :label="projectLabel(project)" :value="project.id"></el-option>
          </el-select>
        </el-form-item>

        <el-form-item label="关键词">
          <el-input
            v-model="keyword"
            clearable
            prefix-icon="el-icon-search"
            placeholder="搜索被试编号、姓名或备注"
            style="width: 280px"
            @keyup.enter.native="loadSubjects"
          ></el-input>
        </el-form-item>

        <el-form-item>
          <el-button type="primary" icon="el-icon-search" :loading="loading" @click="loadSubjects">查询</el-button>
          <el-button @click="resetFilter">重置</el-button>
          <el-button type="success" icon="el-icon-plus" @click="openCreate">新增被试</el-button>
        </el-form-item>
      </el-form>

      <el-alert
        title="被试档案不再强制属于某一个项目；创建时可以不选项目。需要纳入项目时，可以在这里选择项目，也可以到实验项目页面加入项目被试。"
        type="info"
        show-icon
        :closable="false"
      />
    </el-card>

    <el-card class="page-card">
      <div slot="header" class="card-header-row">
        <span>被试档案列表</span>
        <el-tag type="info">用户身份、被试身份、实验项目已解耦</el-tag>
      </div>

      <el-table :data="subjects" border stripe v-loading="loading">
        <el-table-column type="index" label="序号" width="70"></el-table-column>
        <el-table-column prop="subject_code" label="全局被试编号" width="145" show-overflow-tooltip></el-table-column>
        <el-table-column prop="name" label="姓名/代号" width="130" show-overflow-tooltip></el-table-column>
        <el-table-column prop="bind_username" label="绑定用户" width="120" show-overflow-tooltip>
          <template slot-scope="scope">
            <el-tag v-if="scope.row.bind_username" size="mini" type="success">{{ scope.row.bind_username }}</el-tag>
            <el-tag v-else size="mini" type="info">匿名被试</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="gender" label="性别" width="90"></el-table-column>
        <el-table-column prop="age" label="年龄" width="80"></el-table-column>
        <el-table-column label="参与项目" min-width="220" show-overflow-tooltip>
          <template slot-scope="scope">
            <span v-if="scope.row.project_names">{{ scope.row.project_names }}</span>
            <span v-else class="muted-text">未加入项目</span>
          </template>
        </el-table-column>
        <el-table-column prop="created_by_name" label="创建人" width="120" show-overflow-tooltip></el-table-column>
        <el-table-column prop="status" label="状态" width="90"></el-table-column>
        <el-table-column prop="notes" label="备注" min-width="220" show-overflow-tooltip></el-table-column>
        <el-table-column label="操作" width="180" fixed="right">
          <template slot-scope="scope">
            <el-button size="mini" icon="el-icon-edit" @click="openEdit(scope.row)">编辑</el-button>
            <el-button size="mini" type="danger" icon="el-icon-delete" @click="deleteSubject(scope.row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-empty v-if="!loading && subjects.length === 0" description="暂无被试档案"></el-empty>
    </el-card>

    <el-dialog :title="form.id ? '编辑被试档案' : '新增被试档案'" :visible.sync="dialogVisible" width="620px" :close-on-click-modal="false">
      <el-form :model="form" label-width="120px">
        <el-form-item label="全局被试编号">
          <el-input v-model="form.subject_code" placeholder="例如：SUB-0001；不填则后端自动生成"></el-input>
        </el-form-item>

        <el-form-item label="姓名/代号">
          <el-input v-model="form.name" placeholder="可选；匿名被试可填写代号"></el-input>
        </el-form-item>

        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="性别">
              <el-select v-model="form.gender" clearable style="width: 100%">
                <el-option label="男" value="男"></el-option>
                <el-option label="女" value="女"></el-option>
                <el-option label="其他/未填" value="其他/未填"></el-option>
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="年龄">
              <el-input v-model="form.age" placeholder="可选"></el-input>
            </el-form-item>
          </el-col>
        </el-row>

        <el-form-item v-if="!form.id" label="加入实验项目">
          <el-select v-model="form.project_id" clearable filterable placeholder="可选：创建后直接加入某个项目" style="width: 100%">
            <el-option v-for="project in projects" :key="project.id" :label="projectLabel(project)" :value="project.id"></el-option>
          </el-select>
        </el-form-item>

        <el-row v-if="!form.id && form.project_id" :gutter="16">
          <el-col :span="12">
            <el-form-item label="项目内编号">
              <el-input v-model="form.project_subject_code" placeholder="例如 P001-S001"></el-input>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="实验分组">
              <el-input v-model="form.group_name" placeholder="如 实验组/对照组"></el-input>
            </el-form-item>
          </el-col>
        </el-row>

        <el-form-item label="备注">
          <el-input v-model="form.notes" type="textarea" :rows="4" placeholder="记录采集来源、招募说明或特殊注意事项"></el-input>
        </el-form-item>
      </el-form>

      <div slot="footer">
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveSubject">保存</el-button>
      </div>
    </el-dialog>
  </div>
</template>

<script>
export default {
  name: 'SubjectManage',

  data () {
    return {
      subjects: [],
      projects: [],
      keyword: '',
      projectId: '',
      loading: false,
      saving: false,
      dialogVisible: false,
      form: this.emptyForm()
    }
  },

  created () {
    this.loadProjects()
    this.loadSubjects()
  },

  methods: {
    emptyForm () {
      return {
        id: null,
        project_id: '',
        subject_code: '',
        name: '',
        gender: '',
        age: '',
        notes: '',
        project_subject_code: '',
        group_name: ''
      }
    },

    projectLabel (project) {
      if (!project) return ''
      return `${project.name || '未命名项目'}（${project.code || project.id}）`
    },

    async loadProjects () {
      try {
        const resp = await this.$http.get('/research/projects/options')
        const data = this.$unwrap(resp)
        this.projects = Array.isArray(data) ? data : []
      } catch (e) {
        this.projects = []
      }
    },

    async loadSubjects () {
      this.loading = true
      try {
        const resp = await this.$http.get('/research/subjects', {
          params: {
            keyword: this.keyword,
            project_id: this.projectId
          }
        })
        const data = this.$unwrap(resp)
        this.subjects = Array.isArray(data) ? data : []
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '被试列表加载失败')
      } finally {
        this.loading = false
      }
    },

    resetFilter () {
      this.keyword = ''
      this.projectId = ''
      this.loadSubjects()
    },

    openCreate () {
      this.form = this.emptyForm()
      this.form.project_id = this.projectId || ''
      this.dialogVisible = true
    },

    openEdit (row) {
      this.form = Object.assign(this.emptyForm(), row)
      this.dialogVisible = true
    },

    async saveSubject () {
      this.saving = true
      try {
        if (this.form.id) {
          await this.$http.put(`/research/subjects/${this.form.id}`, this.form)
        } else {
          await this.$http.post('/research/subjects', this.form)
        }
        this.$msg.success('被试档案保存成功')
        this.dialogVisible = false
        await this.loadSubjects()
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '被试档案保存失败')
      } finally {
        this.saving = false
      }
    },

    async deleteSubject (row) {
      try {
        await this.$confirm(`确定删除被试档案「${row.subject_code}」吗？该操作只会软删除被试档案，不会删除 EEG 数据。`, '提示', {
          type: 'warning'
        })
        await this.$http.delete(`/research/subjects/${row.id}`)
        this.$msg.success('被试档案已删除')
        await this.loadSubjects()
      } catch (e) {
        if (e !== 'cancel' && e !== 'close') {
          this.$msg.error(this.pickErrorMessage(e) || '被试删除失败')
        }
      }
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
.subject-manage-page {
  width: 100%;
}

.card-header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.muted-text {
  color: #9ca3af;
}
</style>
