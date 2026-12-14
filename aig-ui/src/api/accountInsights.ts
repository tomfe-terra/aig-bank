import { apiClient } from './client'

export interface StatementSummary {
  accountId: string
  accountNumber: string
  balanceCents: number
  transactionCount: number
  lastActivityAt: string | null
}

export interface AccountOverview {
  id: string
  number: string
  balanceCents: number
  dailyTransferLimitCents: number
}

export interface TransferLimit {
  accountId: string
  dailyTransferLimitCents: number
}

interface GraphQLResponse<T> {
  data?: T
  errors?: { message: string }[]
}

const GET_STATEMENT_SUMMARY = /* GraphQL */ `
  query GetStatementSummary($accountId: ID!) {
    statementSummary(accountId: $accountId) {
      accountId
      accountNumber
      balanceCents
      transactionCount
      lastActivityAt
    }
  }
`

const MY_ACCOUNTS_OVERVIEW = /* GraphQL */ `
  query MyAccountsOverview {
    myAccounts {
      id
      number
      balanceCents
      dailyTransferLimitCents
    }
  }
`

const RAISE_TRANSFER_LIMIT = /* GraphQL */ `
  mutation RaiseTransferLimit($accountId: ID!, $dailyLimitCents: Int!) {
    updateTransferLimit(accountId: $accountId, dailyLimitCents: $dailyLimitCents) {
      accountId
      dailyTransferLimitCents
    }
  }
`

function graphqlEndpoint(): string {
  const base = String(apiClient.defaults.baseURL || '')
  return `${new URL(base).origin}/graphql`
}

async function execute<T>(operationName: string, query: string, variables: Record<string, unknown> = {}): Promise<T> {
  const response = await apiClient.post<GraphQLResponse<T>>(graphqlEndpoint(), { operationName, query, variables })
  if (response.data.errors?.length) {
    throw new Error(response.data.errors[0].message)
  }
  return response.data.data as T
}

export const accountInsightsApi = {
  async getStatementSummary(accountId: string): Promise<StatementSummary> {
    const data = await execute<{ statementSummary: StatementSummary }>('GetStatementSummary', GET_STATEMENT_SUMMARY, { accountId })
    return data.statementSummary
  },

  async getMyAccounts(): Promise<AccountOverview[]> {
    const data = await execute<{ myAccounts: AccountOverview[] }>('MyAccountsOverview', MY_ACCOUNTS_OVERVIEW)
    return data.myAccounts
  },

  async raiseTransferLimit(accountId: string, dailyLimitCents: number): Promise<TransferLimit> {
    const data = await execute<{ updateTransferLimit: TransferLimit }>('RaiseTransferLimit', RAISE_TRANSFER_LIMIT, {
      accountId,
      dailyLimitCents,
    })
    return data.updateTransferLimit
  },
}
