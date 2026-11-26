import streamlit as st
from funcoes_auxiliares import conectar_mongo_cepf_gestao, limpar_e_validar_cep
import pandas as pd
import time
import re



st.set_page_config(page_title="Organizações", page_icon=":material/analytics:")





###########################################################################################################
# CONEXÃO COM O BANCO DE DADOS MONGODB
###########################################################################################################

# Conecta-se ao banco de dados MongoDB (usa cache automático para melhorar performance)
db = conectar_mongo_cepf_gestao()


col_projetos = db["projetos"]
df_projetos = pd.DataFrame(list(col_projetos.find()))

col_organizacoes = db["organizacoes"]
df_organizacoes = pd.DataFrame(list(col_organizacoes.find()))

# Organiza em ordem alfabética pela sigla
df_organizacoes = df_organizacoes.sort_values(by=["sigla_organizacao"])


# CARREGAMENTO DE UFs E MUNICÍPIOS

col_uf_municipios = db["ufs_municipios"]

# Documento de UFs
doc_ufs = col_uf_municipios.find_one({"ufs": {"$exists": True}})
df_ufs = pd.DataFrame(doc_ufs["ufs"])

# Documento de municípios
doc_municipios = col_uf_municipios.find_one({"municipios": {"$exists": True}})
df_municipios = pd.DataFrame(doc_municipios["municipios"])

# Listas para selectbox
lista_ufs = [""] + sorted(df_ufs["sigla_uf"].tolist())
lista_municipios = [""] + df_municipios["nome_municipio"].sort_values().tolist()



###########################################################################################################
# FUNÇÕES
###########################################################################################################



def validar_cnpj(cnpj_str):
    """
    Valida apenas o formato do CNPJ.

    Aceita:
    - 99.999.999/9999-99
    - 99999999999999
    """

    cnpj_str = str(cnpj_str).strip()

    padrao_mascarado = re.compile(r"^\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}$")
    padrao_puro = re.compile(r"^\d{14}$")

    return bool(padrao_mascarado.match(cnpj_str) or padrao_puro.match(cnpj_str))


def formatar_cnpj(cnpj_str):
    """
    Converte qualquer CNPJ válido para o formato padrão.
    """

    cnpj_limpo = re.sub(r"\D", "", str(cnpj_str))

    return f"{cnpj_limpo[0:2]}.{cnpj_limpo[2:5]}.{cnpj_limpo[5:8]}/{cnpj_limpo[8:12]}-{cnpj_limpo[12:14]}"





@st.dialog("Editar organização", width="medium")
def editar_organizacao_dialog():

    # Coleção de organizações no MongoDB
    col_organizacoes = db["organizacoes"]


    # ----------------------------------------------------------------------------------------------------
    # MAPA DE CÓDIGOS DOS MUNICÍPIOS
    # ----------------------------------------------------------------------------------------------------

    # Relaciona o código IBGE da UF à respectiva sigla
    sigla_por_codigo_uf = {
        str(int(row["codigo_uf"])).zfill(2): row["sigla_uf"]
        for _, row in df_ufs.iterrows()
    }

    # Relaciona o código IBGE do município ao nome formatado para exibição
    mapa_municipio_codigo_label = {
        int(row["codigo_municipio"]): (
            f'{row["nome_municipio"]} - '
            f'{sigla_por_codigo_uf.get(str(int(row["codigo_municipio"])).zfill(7)[:2], "")}'
        )
        for _, row in df_municipios.iterrows()
    }

    # Lista de códigos ordenada pelo nome formatado do município
    opcoes_codigos_municipios = sorted(
        mapa_municipio_codigo_label.keys(),
        key=lambda codigo: mapa_municipio_codigo_label[codigo].lower()
    )

    # ----------------------------------------------------------------------------------------------------
    # SELECTBOX PARA ESCOLHER A ORGANIZAÇÃO
    # ----------------------------------------------------------------------------------------------------

    # Cria coluna concatenada
    df_organizacoes["org_label"] = (
        df_organizacoes["sigla_organizacao"]
        + " - "
        + df_organizacoes["nome_organizacao"]
    )

    # Lista de opções
    opcoes = df_organizacoes["org_label"].tolist()

    # Mapa label -> id
    mapa_org_label_id = {
        row["org_label"]: row["_id"]
        for _, row in df_organizacoes.iterrows()
    }

    # Selectbox
    escolha = st.selectbox(
        "Selecione a organização",
        options=opcoes,
        index=None,
        placeholder="Escolha uma organização"
    )

    # ----------------------------------------------------------------------------------------------------
    # CARREGAMENTO DOS DADOS DA ORGANIZAÇÃO SELECIONADA
    # ----------------------------------------------------------------------------------------------------

    if escolha:

        # Recupera o id da organização selecionada
        org_id = mapa_org_label_id.get(escolha)

        # Busca no banco pelo _id
        org = col_organizacoes.find_one({"_id": org_id})

        if org:

            ################################################################################################
            # ATUALIZA SESSION STATE AO TROCAR ORGANIZAÇÃO
            ################################################################################################

            # controla troca da organização selecionada
            if st.session_state.get("org_edicao_atual") != str(org_id):

                st.session_state.org_edicao_atual = str(org_id)

                # dados principais
                st.session_state.cnpj_input = org.get("cnpj", "")
                st.session_state.sigla_organizacao_input = org.get("sigla_organizacao", "")
                st.session_state.nome_organizacao_input = org.get("nome_organizacao", "")

                # novos campos
                st.session_state.inscricao_estadual_input = org.get("inscricao_estadual", "")
                st.session_state.email_geral_input = org.get("email_geral", "")
                st.session_state.website_redes_input = org.get("website_redes_sociais", "")

                # localização
                st.session_state.endereco_input = org.get("endereco", "")

                st.session_state.uf_input = (
                    org.get("uf", {}).get("sigla", "")
                    if org.get("uf") else ""
                )

                # Recupera o código IBGE do município
                codigo_municipio = org.get("municipio", {}).get("codigo_municipio")

                st.session_state.municipio_codigo_input = (
                    int(codigo_municipio)
                    if codigo_municipio is not None else None
                )

                st.session_state.cep_input = org.get("cep", "")

            # ----------------------------------------------------------------------------------------------
            # CAMPOS DE EDIÇÃO
            # ----------------------------------------------------------------------------------------------

            ################################################################################################
            # CAMPOS PRINCIPAIS DA ORGANIZAÇÃO
            ################################################################################################

            with st.container(horizontal=True):

                # Campo para edição da sigla
                st.text_input(
                    "Sigla da organização *",
                    key="sigla_organizacao_input"
                )

                # Campo para edição do nome
                st.text_input(
                    "Nome da organização *",
                    key="nome_organizacao_input"
                )

            # -------------------------------------------------------------------------------------------------
            # CNPJ E INSCRIÇÃO ESTADUAL
            # -------------------------------------------------------------------------------------------------

            with st.container(horizontal=True):

                # Campo para edição do CNPJ
                st.text_input(
                    "CNPJ *",
                    key="cnpj_input"
                )

                # Campo para edição da inscrição estadual
                st.text_input(
                    "Inscrição estadual",
                    key="inscricao_estadual_input"
                )

            # -------------------------------------------------------------------------------------------------
            # E-MAIL E WEBSITE / REDES SOCIAIS
            # -------------------------------------------------------------------------------------------------

            with st.container(horizontal=True):

                # Campo para edição do e-mail geral
                st.text_input(
                    "E-mail geral *",
                    key="email_geral_input"
                )

                # Campo para edição do website / redes sociais
                st.text_input(
                    "Website / Redes sociais",
                    key="website_redes_input"
                )

            # -------------------------------------------------------------------------------------------------
            # CAMPOS DE LOCALIZAÇÃO
            # -------------------------------------------------------------------------------------------------

            st.text_input(
                "Endereço *",
                key="endereco_input"
            )

            with st.container(horizontal=True):

                st.selectbox(
                    "UF *",
                    options=lista_ufs,
                    key="uf_input",
                    width=150
                )

                st.selectbox(
                    "Município *",
                    options=opcoes_codigos_municipios,
                    format_func=lambda codigo: mapa_municipio_codigo_label[codigo],
                    index=None,
                    placeholder="Selecione o município",
                    key="municipio_codigo_input",
                    width="stretch"
                )

                st.text_input(
                    "CEP *",
                    key="cep_input",
                    width=200
                )

            st.write("")

            # ----------------------------------------------------------------------------------------------
            # BOTÃO DE SALVAR ALTERAÇÕES
            # ----------------------------------------------------------------------------------------------

            if st.button("Salvar alterações", type="primary"):

                ###################################################################################################
                # PROCESSAMENTO DO FORMULÁRIO
                ###################################################################################################

                # Obtém valores atuais do formulário
                sigla_organizacao = st.session_state.sigla_organizacao_input.strip()
                nome_organizacao = st.session_state.nome_organizacao_input.strip()
                cnpj = st.session_state.cnpj_input.strip()

                inscricao_estadual = st.session_state.inscricao_estadual_input.strip()
                email_geral = st.session_state.email_geral_input.strip()
                website_redes_sociais = st.session_state.website_redes_input.strip()

                endereco = st.session_state.endereco_input.strip()
                uf = st.session_state.uf_input
                municipio_codigo = st.session_state.municipio_codigo_input
                cep_raw = st.session_state.cep_input.strip()

                cep_limpo, cep_valido = limpar_e_validar_cep(cep_raw)

                # -------------------------------------------------------------------------------------------------
                # VALIDAÇÕES
                # -------------------------------------------------------------------------------------------------

                if not sigla_organizacao or not nome_organizacao or not cnpj \
                or not email_geral or not endereco or not uf \
                or municipio_codigo is None or not cep_raw:

                    st.error("Todos os campos obrigatórios devem ser preenchidos.")

                elif not validar_cnpj(cnpj):

                    st.error("CNPJ inválido.")

                elif not cep_valido:

                    st.error("CEP inválido. Informe um CEP com exatamente 8 números.")

                else:

                    # Padroniza o CNPJ antes de salvar no banco
                    cnpj = formatar_cnpj(cnpj)

                    # ------------------------------------------------------------------------------------------
                    # VERIFICAÇÃO DE DUPLICIDADE
                    # ------------------------------------------------------------------------------------------

                    # Busca outra organização com a mesma sigla
                    sigla_existente = col_organizacoes.find_one({
                        "sigla_organizacao": sigla_organizacao,
                        "_id": {"$ne": org["_id"]}
                    })

                    # Busca outra organização com o mesmo CNPJ
                    cnpj_existente = col_organizacoes.find_one({
                        "cnpj": cnpj,
                        "_id": {"$ne": org["_id"]}
                    })

                    # Tratamento de duplicidade de sigla
                    if sigla_existente:

                        st.error(
                            f"A sigla '{sigla_organizacao}' já está cadastrada em outra organização."
                        )

                    # Tratamento de duplicidade de CNPJ
                    elif cnpj_existente:

                        st.error(
                            f"O CNPJ '{cnpj}' já está cadastrado em outra organização."
                        )

                    else:

                        ###################################################################################################
                        # ATUALIZAÇÃO DO DOCUMENTO NO BANCO
                        ###################################################################################################

                        # -------------------------------------------------------------------------------------------------
                        # BUSCA DE UF E MUNICÍPIO
                        # -------------------------------------------------------------------------------------------------

                        uf_doc = df_ufs[df_ufs["sigla_uf"] == uf].iloc[0]

                        # Recupera os dados do município pelo código IBGE
                        municipio_doc = df_municipios[
                            df_municipios["codigo_municipio"].astype(int) == int(municipio_codigo)
                        ].iloc[0]

                        # -------------------------------------------------------------------------------------------------
                        # ATUALIZA DOCUMENTO
                        # -------------------------------------------------------------------------------------------------

                        col_organizacoes.update_one(
                            {"_id": org["_id"]},
                            {
                                "$set": {
                                    "sigla_organizacao": sigla_organizacao,
                                    "nome_organizacao": nome_organizacao,
                                    "cnpj": cnpj,
                                    "inscricao_estadual": inscricao_estadual,
                                    "email_geral": email_geral,
                                    "website_redes_sociais": website_redes_sociais,
                                    "endereco": endereco,
                                    "uf": {
                                        "sigla": uf_doc["sigla_uf"],
                                        "nome": uf_doc["nome_uf"],
                                        "codigo_uf": int(uf_doc["codigo_uf"])
                                    },
                                    "municipio": {
                                        "nome": municipio_doc["nome_municipio"],
                                        "codigo_municipio": int(municipio_doc["codigo_municipio"])
                                    },
                                    "cep": cep_limpo
                                }
                            }
                        )

                        st.success(
                            "Organização atualizada com sucesso!",
                            icon=":material/check:"
                        )

                        time.sleep(3)

                        st.rerun()







###########################################################################################################
# TRATAMENTO DE DADOS   
###########################################################################################################


# --------------------------------------------------
# CONTAGEM DE PROJETOS POR ORGANIZAÇÃO (USANDO ID)
# --------------------------------------------------

# Conta projetos agrupando pelo id da organização
contagem_projetos = df_projetos["id_organizacao"].value_counts()

# Merge usando o _id da organização
df_organizacoes = df_organizacoes.merge(
    contagem_projetos.rename("quantidade_projetos"),
    left_on="_id",
    right_index=True,
    how="left"
)

# Organizações sem projeto ficam com 0
df_organizacoes["quantidade_projetos"] = (
    df_organizacoes["quantidade_projetos"].fillna(0).astype(int)
)





###########################################################################################################
# INTERFACE PRINCIPAL DA PÁGINA
###########################################################################################################


# Logo do sidebar
st.logo("images/ieb_logo.svg", size='large')

# Título da página
st.header("Organizações")

st.write('')
st.write('')

# Contagem de organizações
st.write(f"**{df_organizacoes['sigla_organizacao'].nunique()} organizações cadastradas**")
st.write('')


with st.container(horizontal=True, horizontal_alignment="right"):

    if st.button("Editar organização", icon=":material/edit:", width=250):
        editar_organizacao_dialog()

st.write('')

# -------------------------------------------------------------------------------------------------
# PREPARAÇÃO DE CAMPOS DE LOCALIZAÇÃO PARA EXIBIÇÃO
# -------------------------------------------------------------------------------------------------

df_organizacoes["uf_sigla"] = df_organizacoes["uf"].apply(
    lambda x: x.get("sigla") if isinstance(x, dict) else ""
)

df_organizacoes["municipio_nome"] = df_organizacoes["municipio"].apply(
    lambda x: x.get("nome") if isinstance(x, dict) else ""
)


df_exibicao = df_organizacoes.drop(columns=["_id"])



st.dataframe(df_exibicao, 

            column_order=[
                "sigla_organizacao",
                "nome_organizacao",
                "cnpj",
                "inscricao_estadual",
                "email_geral",
                "website_redes_sociais",
                "endereco",
                "uf_sigla",
                "municipio_nome",
                "cep",
                "quantidade_projetos"
            ],


            hide_index=True,

            column_config={

                "sigla_organizacao": st.column_config.Column(
                    label="Sigla",
                    width="small"
                ),

                "nome_organizacao": st.column_config.Column(
                    label="Nome",
                    width="medium"
                ),

                "cnpj": st.column_config.Column(
                    label="CNPJ",
                    width="medium"
                ),

                "inscricao_estadual": st.column_config.Column(
                    label="Inscrição Estadual",
                    width="medium"
                ),

                "email_geral": st.column_config.Column(
                    label="E-mail Geral",
                    width="medium"
                ),

                "website_redes_sociais": st.column_config.Column(
                    label="Website / Redes Sociais",
                    width="large"
                ),

                "quantidade_projetos": st.column_config.Column(
                    label="Projetos",
                    width="small"
                ),

                "endereco": st.column_config.Column(
                    label="Endereço",
                    width="medium"
                ),

                "uf_sigla": st.column_config.Column(
                    label="UF",
                    width="small"
                ),

                "municipio_nome": st.column_config.Column(
                    label="Município",
                    width="small"
                ),

                "cep": st.column_config.Column(
                    label="CEP",
                    width="small"
                ),
            }

)
